import requests
from playwright.sync_api import sync_playwright
from typing import Optional, Union
import time

class ContentFetcher:
    def __init__(self, use_browser=True, headless=True):
        self.use_browser = use_browser
        self.headless = headless
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
        }

    def fetch(self, url: str) -> Union[str, bytes, None]:
        """
        Fetch content from a URL. Tries requests first, then Playwright if needed or configured.
        """
        if not self.use_browser:
            return self._fetch_requests(url)
        
        # Heuristic: if it's a PDF, use requests
        if url.lower().endswith(".pdf"):
            return self._fetch_requests(url, is_binary=True)

        try:
            return self._fetch_playwright(url)
        except Exception as e:
            print(f"Playwright fetch failed for {url}: {e}. Falling back to requests.")
            return self._fetch_requests(url)

    def _fetch_requests(self, url: str, is_binary=False):
        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            response.raise_for_status()
            if is_binary:
                return response.content # Return bytes for PDF
            return response.text
        except Exception as e:
            print(f"Requests fetch failed for {url}: {e}")
            return None

    def _fetch_playwright(self, url: str) -> str:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=self.headless)
            context = browser.new_context(user_agent=self.headers["User-Agent"])
            page = context.new_page()
            
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                
                # Scroll to bottom to trigger lazy loading
                self._scroll_to_bottom(page)
                
                content = page.content()
                return content
            finally:
                browser.close()

    def _scroll_to_bottom(self, page):
        """
        Scroll to the bottom of the page to handle infinite scroll.
        """
        last_height = page.evaluate("document.body.scrollHeight")
        while True:
            page.evaluate("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1)  # Wait to load page
            new_height = page.evaluate("document.body.scrollHeight")
            if new_height == last_height:
                break
            last_height = new_height
