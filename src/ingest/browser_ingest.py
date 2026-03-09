import os
import time
import logging
from typing import List, Optional, Set
from datetime import datetime
from playwright.sync_api import sync_playwright, Page, Locator, TimeoutError
from playwright_stealth import Stealth
from ..models import LikedItem, ContentType, ExtractedContent
from .base import BaseIngester

logger = logging.getLogger(__name__)

class BrowserIngester(BaseIngester):
    """
    Ingest likes from Twitter/X via browser automation (Playwright).
    Mimics actionbook-rs behavior: persistent context, stealth, CDP.
    """
    def __init__(self, headless: bool = True):
        self.username = os.getenv("TWITTER_USERNAME")
        self.password = os.getenv("TWITTER_PASSWORD")
        self.email = os.getenv("TWITTER_EMAIL")
        self.user_data_dir = os.getenv("BROWSER_USER_DATA_DIR", "data/browser_context")
        self.chrome_profile_dir = os.getenv("CHROME_PROFILE_DIR")
        self.chrome_cdp_url = os.getenv("CHROME_CDP_URL")
        self.cdp_timeout_ms = int(os.getenv("CHROME_CDP_TIMEOUT_MS", "30000"))
        # Ensure user data dir exists
        os.makedirs(self.user_data_dir, exist_ok=True)
        
        # Prefer explicit constructor arg; allow env override when set.
        headless_env = os.getenv("HEADLESS")
        self.headless = headless if headless_env is None else headless_env.lower() == "true"
        self.proxy_url = os.getenv("PROXY_URL")
        self.manual_login_wait_seconds = int(os.getenv("MANUAL_LOGIN_WAIT_SECONDS", "90"))
        
        if not self.username or not self.password:
            logger.warning("Twitter credentials not set. BrowserIngester might fail to login.")

    def fetch_likes(
        self,
        limit: int = 10,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> List[LikedItem]:
        items = []
        
        with sync_playwright() as p:
            context = None
            browser = None
            # Launch persistent context
            logger.info(f"Launching browser with user data dir: {self.user_data_dir}")
            try:
                if self.chrome_cdp_url:
                    logger.info(f"Connecting to existing Chrome via CDP: {self.chrome_cdp_url}")
                    browser = p.chromium.connect_over_cdp(self.chrome_cdp_url, timeout=self.cdp_timeout_ms)
                    if browser.contexts:
                        context = browser.contexts[0]
                    else:
                        context = browser.new_context()
                else:
                    # Configure Proxy if set
                    proxy_settings = {"server": self.proxy_url} if self.proxy_url else None
                    if proxy_settings:
                        logger.info(f"Using proxy: {self.proxy_url}")

                    context = p.chromium.launch_persistent_context(
                        user_data_dir=self.user_data_dir,
                        headless=self.headless,
                        proxy=proxy_settings,
                        channel="chrome",
                        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
                        ignore_https_errors=True,
                        args=[
                            "--disable-blink-features=AutomationControlled",
                            "--no-sandbox",
                            "--disable-infobars",
                            "--disable-dev-shm-usage",
                            "--disable-browser-side-navigation",
                            "--disable-gpu",
                            "--disable-features=IsolateOrigins,site-per-process",
                        ] + ([f"--profile-directory={self.chrome_profile_dir}"] if self.chrome_profile_dir else []),
                        viewport={"width": 1280, "height": 800}
                    )
            except Exception as e:
                logger.error(f"Failed to launch browser: {e}")
                if self.chrome_cdp_url:
                    logger.error(
                        "CDP connection failed. Ensure Chrome is started with remote debugging enabled, e.g. "
                        "`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome --remote-debugging-port=9222`."
                    )
                return []
            
            # In CDP mode we prefer a fresh tab to avoid hijacking the user's active tab.
            page = context.new_page() if self.chrome_cdp_url else (context.pages[0] if context.pages else context.new_page())
            
            # Apply stealth to avoid detection
            try:
                Stealth().apply_stealth_sync(page)
            except Exception as e:
                logger.warning(f"Failed to apply stealth: {e}")
            
            try:
                # 1. Ensure Login
                logger.info("Navigating to Home...")
                page.goto("https://x.com/home", wait_until="domcontentloaded")
                time.sleep(10) # Wait for redirect or load
                
                # Check for login indicators
                if self._is_login_page(page):
                    logger.info("Not logged in (Redirected to login). Attempting login...")
                    if not self._perform_login(page):
                        logger.error("Login failed. Aborting.")
                        return []
                elif not self._is_logged_in(page):
                    logger.warning("Not on login page but also not logged in. Trying to refresh...")
                    self._take_screenshot(page, "not_logged_in_before_refresh")
                    page.reload(wait_until="domcontentloaded")
                    time.sleep(10)
                    
                    if not self._is_logged_in(page):
                         logger.warning("Still not logged in after refresh. Taking screenshot.")
                         self._take_screenshot(page, "login_issue_after_refresh")
                         
                         # Force navigation to login page as last resort
                         logger.info("Forcing navigation to login page...")
                         if not self._perform_login(page):
                             return []
                else:
                    logger.info("Already logged in.")
                
                # 2. Go to Likes Page
                likes_url = f"https://x.com/{self.username}/likes"
                logger.info(f"Navigating to {likes_url}")
                page.goto(likes_url, wait_until="domcontentloaded")
                time.sleep(10) # Wait for initial load
                
                # Take screenshot after navigation
                if not os.path.exists("debug_screenshots"):
                    os.makedirs("debug_screenshots")
                screenshot_path = f"debug_screenshots/likes_page_{int(time.time())}.png"
                page.screenshot(path=screenshot_path)
                logger.info(f"Screenshot saved to {screenshot_path}")
                
                # 3. Scroll and Collect
                collected_ids: Set[str] = set()
                scroll_attempts = 0
                max_scroll_attempts = int(os.getenv("MAX_SCROLL_ATTEMPTS", "200"))
                last_height = 0
                consecutive_older_pages = 0
                
                # Initial wait for content
                try:
                    page.wait_for_selector('article[data-testid="tweet"]', timeout=10000)
                except Exception:
                     # Check for empty/retry/error before entering loop
                    if page.locator('text=Retry').count() > 0:
                        page.click('text=Retry')
                        time.sleep(3)
                    elif page.locator('[data-testid="emptyState"]').count() > 0:
                        logger.info("Likes page is empty.")
                        return items
                    else:
                        if not os.path.exists("debug_screenshots"):
                             os.makedirs("debug_screenshots")
                        page.screenshot(path=f"debug_screenshots/initial_load_fail_{int(time.time())}.png")
                        logger.warning("Initial load failed or no tweets found. Continuing to loop...")

                while len(items) < limit and scroll_attempts < max_scroll_attempts:
                    # Find all tweets
                    tweets = page.locator('article[data-testid="tweet"]').all()
                    
                    # If no tweets found, check for issues again
                    if not tweets:
                        logger.warning("No tweets found in locator. Checking page state...")
                        if page.locator('text=Retry').count() > 0:
                            page.click('text=Retry')
                            time.sleep(3)
                            continue
                        # If still no tweets, maybe break or continue scrolling
                        # But scrolling won't help if top is empty.
                    
                    logger.info(f"Found {len(tweets)} tweets on screen.")
                    
                    new_items_found = False
                    page_has_older_than_since = False
                    page_has_in_range = False
                    for tweet in tweets:
                        if len(items) >= limit:
                            break
                            
                        try:
                            item = self._parse_tweet(tweet)
                            if item and item.id not in collected_ids:
                                if self._is_before_since(item, since):
                                    page_has_older_than_since = True
                                    continue
                                if self._is_after_until(item, until):
                                    continue

                                items.append(item)
                                collected_ids.add(item.id)
                                new_items_found = True
                                page_has_in_range = True
                                content_type = item.content_type.value if hasattr(item.content_type, "value") else str(item.content_type)
                                logger.info(f"Collected item {item.id} ({content_type})")
                        except Exception as e:
                            logger.warning(f"Failed to parse tweet: {e}")
                            continue

                    if len(items) >= limit:
                        break

                    if since and page_has_older_than_since and not page_has_in_range:
                        consecutive_older_pages += 1
                        logger.info(
                            f"Detected older-than-since content page ({consecutive_older_pages}/2)."
                        )
                        if consecutive_older_pages >= 2:
                            logger.info("Reached content older than requested date range. Stopping scroll.")
                            break
                    else:
                        consecutive_older_pages = 0

                    # Scroll down
                    current_height = page.evaluate("document.body.scrollHeight")
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    time.sleep(2) # Wait for lazy load
                    
                    # Check if height changed
                    new_height = page.evaluate("document.body.scrollHeight")
                    if new_height == last_height:
                        logger.info("Reached bottom of page or no new content loaded.")
                        # Try one more wait
                        time.sleep(2)
                        new_height = page.evaluate("document.body.scrollHeight")
                        if new_height == last_height:
                            break
                    last_height = new_height
                    scroll_attempts += 1
                    
            except Exception as e:
                logger.error(f"Error during browser ingestion: {e}", exc_info=True)
                # Take screenshot on error for debug
                if not os.path.exists("debug_screenshots"):
                    os.makedirs("debug_screenshots")
                page.screenshot(path=f"debug_screenshots/error_{int(time.time())}.png")
                
            finally:
                if self.chrome_cdp_url:
                    logger.info("CDP mode: leaving local Chrome/profile running.")
                    try:
                        page.close()
                    except Exception:
                        pass
                else:
                    context.close()
                
        return items

    def _is_before_since(self, item: LikedItem, since: datetime | None) -> bool:
        if not since:
            return False
        return item.liked_at.date() < since.date()

    def _is_after_until(self, item: LikedItem, until: datetime | None) -> bool:
        if not until:
            return False
        return item.liked_at.date() > until.date()

    def _is_x_article_url(self, url: str | None) -> bool:
        if not url:
            return False
        return (
            ("x.com" in url or "twitter.com" in url)
            and (
                "/i/article/" in url
                or "/i/articles/" in url
                or "/articles/" in url
            )
        )

    def _is_logged_in(self, page: Page) -> bool:
        # Check for something only visible when logged in, e.g., Profile link or specific data-testid
        try:
            # "SideNav_AccountSwitcher_Button" or just check if login input is absent and home link present
            page.wait_for_selector('[data-testid="SideNav_AccountSwitcher_Button"]', timeout=3000)
            return True
        except:
            return False

    def _is_login_page(self, page: Page) -> bool:
        # Check if URL contains 'login' or if login inputs are present
        return "login" in page.url or page.locator('input[autocomplete="username"]').count() > 0

    def _take_screenshot(self, page: Page, name_prefix: str):
        try:
            if not os.path.exists("debug_screenshots"):
                os.makedirs("debug_screenshots")
            filename = f"debug_screenshots/{name_prefix}_{int(time.time())}.png"
            page.screenshot(path=filename)
            logger.info(f"Screenshot saved: {filename}")
        except Exception as e:
            logger.warning(f"Failed to take screenshot: {e}")

    def _perform_login(self, page: Page) -> bool:
        try:
            # Go to login page
            logger.info("Navigating to login page...")
            page.goto("https://x.com/i/flow/login", wait_until="domcontentloaded")
            time.sleep(5)
            
            # Check for "Something went wrong"
            if page.locator('text="Something went wrong"').count() > 0 or page.locator('text="Try again"').count() > 0:
                logger.warning("Detected error page. Attempting to reload...")
                page.reload(wait_until="domcontentloaded")
                time.sleep(5)

            self._take_screenshot(page, "login_page_loaded")
            
            # Username
            logger.info("Filling username...")
            try:
                page.wait_for_selector('input[autocomplete="username"]', timeout=10000)
                page.fill('input[autocomplete="username"]', self.username)
                time.sleep(1) # Wait a bit after filling
                # Click Next instead of Enter
                # X usually has a "Next" button with text="Next" or role="button"
                next_button = page.locator('text=Next').first
                if next_button.count() > 0:
                    next_button.click()
                else:
                    page.keyboard.press("Enter")
                
                # Wait for password input OR verification input
                # Sometimes it asks for verification (email/phone) first
                try:
                    # Wait for either password or text input (for verification)
                    # We poll for both
                    for _ in range(10): # Try for 10 seconds
                        if page.locator('input[name="password"]').count() > 0:
                            break
                        if page.locator('input[name="text"]').count() > 0:
                            break
                        time.sleep(1)
                except:
                    pass
                
            except TimeoutError:
                logger.error("Username field not found. Maybe already logged in or blocked.")
                self._take_screenshot(page, "username_not_found")
                return False

            # X may immediately return a risk-control banner and keep us on username page.
            if self._has_login_error(page):
                self._take_screenshot(page, "login_rejected_after_username")
                return self._handle_manual_login_if_possible(page, "username_submitted")

            # Check for unusual activity / email verification
            try:
                # If asking for phone or email (usually input name="text")
                email_input = page.locator('input[name="text"]')
                if email_input.count() > 0 and page.locator('input[name="password"]').count() == 0:
                     if self._has_login_error(page):
                         self._take_screenshot(page, "login_rejected_before_verification")
                         return self._handle_manual_login_if_possible(page, "verification_step")

                     logger.warning("Twitter asking for verification (email/phone).")
                     self._take_screenshot(page, "verification_needed")
                     
                     # Check if we have an email configured
                     if self.email:
                         logger.info("Filling verification with configured email...")
                         email_input.fill(self.email)
                     else:
                         # Fallback to username if no email provided
                         logger.warning("No TWITTER_EMAIL configured. Trying username again as fallback...")
                         email_input.fill(self.username)
                     
                     # Click Next again
                     next_button = page.locator('text=Next').first
                     if next_button.count() > 0:
                        next_button.click()
                     else:
                        page.keyboard.press("Enter")
                     
                     # Wait for password field to appear after verification
                     try:
                        page.wait_for_selector('input[name="password"]', timeout=10000)
                     except:
                        pass
            except Exception as e:
                logger.warning(f"Error checking verification: {e}")

            # Password
            logger.info("Filling password...")
            try:
                page.wait_for_selector('input[name="password"]', timeout=10000)
                page.fill('input[name="password"]', self.password)
                time.sleep(1)
                
                # Click Login button
                login_button = page.locator('[data-testid="LoginForm_Login_Button"]').first
                if login_button.count() > 0:
                    login_button.click()
                else:
                    page.keyboard.press("Enter")
                time.sleep(5)
            except TimeoutError:
                logger.error("Password field not found.")
                self._take_screenshot(page, "password_not_found")
                if self._has_login_error(page):
                    return self._handle_manual_login_if_possible(page, "password_not_found")
                return False
            
            # Wait for home
            try:
                page.wait_for_selector('[data-testid="SideNav_AccountSwitcher_Button"]', timeout=20000)
                logger.info("Login successful.")
                return True
            except TimeoutError:
                logger.error("Login timeout. Home page not loaded.")
                self._take_screenshot(page, "login_timeout")
                return False
                
        except Exception as e:
            logger.error(f"Login failed: {e}")
            self._take_screenshot(page, "login_exception")
            return False

    def _has_login_error(self, page: Page) -> bool:
        error_patterns = [
            "Could not log you in now",
            "Please try again later",
            "Something went wrong",
            "Try again",
        ]
        for pattern in error_patterns:
            if page.locator(f'text="{pattern}"').count() > 0 or page.locator(f"text={pattern}").count() > 0:
                logger.warning(f"Detected login error banner: {pattern}")
                return True
        return False

    def _handle_manual_login_if_possible(self, page: Page, stage: str) -> bool:
        """
        In visible mode, allow manual intervention for anti-bot checks/captchas.
        """
        if self.headless:
            logger.error(f"Login blocked at stage={stage} and running headless. Cannot recover automatically.")
            return False

        logger.warning(
            f"Login blocked at stage={stage}. Please complete login manually in the open browser window "
            f"within {self.manual_login_wait_seconds} seconds."
        )
        self._take_screenshot(page, f"manual_login_required_{stage}")

        deadline = time.time() + self.manual_login_wait_seconds
        while time.time() < deadline:
            if self._is_logged_in(page):
                logger.info("Manual login completed successfully.")
                return True
            time.sleep(2)

        logger.error("Manual login window expired without successful sign-in.")
        self._take_screenshot(page, "manual_login_timeout")
        return False

    def _parse_tweet(self, tweet: Locator) -> Optional[LikedItem]:
        # Extract basic info
        text_locator = tweet.locator('[data-testid="tweetText"]')
        text = text_locator.text_content() if text_locator.count() > 0 else ""
        
        # Extract Timestamp/ID/URL
        time_locator = tweet.locator('time').first
        if time_locator.count() == 0:
            return None
            
        timestamp_str = time_locator.get_attribute('datetime')
        try:
            liked_at = datetime.fromisoformat(timestamp_str.replace("Z", "+00:00"))
        except:
            liked_at = datetime.now()
        
        # URL is in the closest 'a' tag to the time element usually, or parent
        # The time element is wrapped in a link to the tweet
        tweet_link = time_locator.locator('xpath=..')
        tweet_url = tweet_link.get_attribute('href')
        
        if not tweet_url or "/status/" not in tweet_url:
            # Fallback
            tweet_link = tweet.locator('a[href*="/status/"]').first
            tweet_url = tweet_link.get_attribute('href')

        if not tweet_url:
             return None

        full_url = f"https://x.com{tweet_url}"
        tweet_id = tweet_url.split('/')[-1]
        
        # Classify Content Type
        content_type = ContentType.TWEET
        if self._is_x_article_url(full_url):
            content_type = ContentType.ARTICLE
        
        # 1. Check for Thread
        # Heuristic: Check if text indicates thread (e.g. "1/", "1/n")
        # Or if "Show this thread" link exists
        if "Show this thread" in tweet.text_content():
            content_type = ContentType.THREAD
        elif text and (text.startswith("1/") or text.startswith("1.")):
            content_type = ContentType.THREAD
            
        # 2. Check for Comment (Reply)
        # Look for "Replying to" text above the tweet text
        if "Replying to" in tweet.text_content():
            content_type = ContentType.COMMENT
            
        # 3. Check for Blog/External Link
        # Look for card wrapper
        card_wrapper = tweet.locator('[data-testid="card.wrapper"]')
        if card_wrapper.count() > 0:
            # Check for video
            if tweet.locator('[data-testid="videoPlayer"]').count() > 0:
                content_type = ContentType.VIDEO
            else:
                # Check link inside card
                card_link = card_wrapper.locator('a').first
                if card_link.count() > 0:
                    href = card_link.get_attribute('href')
                    if href:
                        if "arxiv.org" in href or ".pdf" in href:
                            content_type = ContentType.PAPER
                        elif "youtube.com" in href or "youtu.be" in href:
                            content_type = ContentType.VIDEO
                        elif self._is_x_article_url(href):
                            content_type = ContentType.ARTICLE
                            full_url = href
                        elif "x.com" not in href and "twitter.com" not in href:
                            content_type = ContentType.BLOG
                            # Use external link as the source URL for fetching content
                            full_url = href
        
        extracted = None
        # For internal types, we can pre-populate extracted content
        if content_type in [ContentType.TWEET, ContentType.THREAD, ContentType.COMMENT]:
            # Extract author
            author_locator = tweet.locator('[data-testid="User-Name"]').first
            author = author_locator.text_content() if author_locator.count() > 0 else "Unknown"
            
            extracted = ExtractedContent(
                title=f"Tweet by {author}",
                author=author,
                content_text=text,
                content_html=None # We don't save raw HTML for tweets for now
            )
            
        return LikedItem(
            id=tweet_id,
            source_url=full_url,
            liked_at=liked_at,
            original_text=text,
            content_type=content_type,
            extracted=extracted
        )
