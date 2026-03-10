import argparse
import sys
import logging
from typing import Optional
from datetime import datetime
from tqdm import tqdm

from .obsidian_sync import ObsidianSyncError, ObsidianSyncer
from .utils import normalize_url

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"Invalid date '{value}'. Use YYYY-MM-DD format.")


def main():
    parser = argparse.ArgumentParser(description="X-Likes Agent System")
    parser.add_argument("--limit", type=int, default=5, help="Number of items to process")
    parser.add_argument("--all", action="store_true", help="Try to fetch all likes in the date range")
    parser.add_argument("--since", type=str, default=None, help="Start date (YYYY-MM-DD), inclusive")
    parser.add_argument("--until", type=str, default=None, help="End date (YYYY-MM-DD), inclusive")
    parser.add_argument("--mock", action="store_true", help="Use mock data")
    parser.add_argument("--api", action="store_true", help="Use Twitter API")
    parser.add_argument("--browser", action="store_true", help="Use Browser Automation (Playwright)")
    parser.add_argument("--visible", action="store_true", help="Run browser in visible mode")
    parser.add_argument(
        "--sync-obsidian",
        action="store_true",
        help="Sync generated markdown reports to Obsidian vault after processing",
    )
    parser.add_argument(
        "--sync-only",
        action="store_true",
        help="Sync existing output markdown reports to Obsidian only (skip ingest/analyze)",
    )
    args = parser.parse_args()

    logger.info("Starting X-Likes Agent System...")

    if args.sync_only:
        logger.info("Running sync-only mode for Obsidian...")
        try:
            ObsidianSyncer().run()
            logger.info("Done!")
            return
        except ObsidianSyncError as e:
            logger.error(f"Obsidian sync failed: {e}")
            sys.exit(1)

    from .ingest.mock import MockIngester
    from .ingest.twitter_api import TwitterApiIngester
    from .ingest.browser_ingest import BrowserIngester
    from .browser.fetcher import ContentFetcher
    from .parser.extractor import ContentExtractor
    from .agents.classifier import ClassifierAgent
    from .agents.summarizer import SummarizerAgent
    from .knowledge_base.writer import KnowledgeBaseWriter

    # 1. Initialize Components
    if args.api:
        ingester = TwitterApiIngester()
    elif args.browser:
        ingester = BrowserIngester(headless=not args.visible)
    elif args.mock:
        ingester = MockIngester()
    else:
        # Default to browser if configured, or mock
        # For safety, let's default to mock if no explicit flag
        ingester = MockIngester()
        logger.info("No ingester selected. Defaulting to --mock.")

    fetcher = ContentFetcher(headless=not args.visible)
    extractor = ContentExtractor()
    classifier = ClassifierAgent()
    summarizer = SummarizerAgent()
    writer = KnowledgeBaseWriter()

    try:
        since_dt = _parse_date(args.since)
        until_dt = _parse_date(args.until)
    except ValueError as e:
        logger.error(str(e))
        return

    if since_dt and until_dt and since_dt > until_dt:
        logger.error("--since cannot be later than --until.")
        return

    fetch_limit = 100000 if args.all else args.limit
    logger.info(
        f"Fetching likes (limit={fetch_limit}, since={args.since or '-'}, until={args.until or '-'})..."
    )
    items = ingester.fetch_likes(limit=fetch_limit, since=since_dt, until=until_dt)
    if since_dt or until_dt:
        filtered_items = []
        for item in items:
            d = item.liked_at.date()
            if since_dt and d < since_dt.date():
                continue
            if until_dt and d > until_dt.date():
                continue
            filtered_items.append(item)
        items = filtered_items
        logger.info(f"Items in date range: {len(items)}")
    
    processed_items = []

    # 3. Process Pipeline
    for item in tqdm(items, desc="Processing items"):
        try:
            logger.info(f"Processing item {item.id}: {item.source_url}")
            
            # Deduplication & Normalization
            item.canonical_url = normalize_url(item.source_url)
            # You might want to update ID based on canonical URL here if needed
            # item.id = generate_content_id(item.canonical_url) 
            
            # Fetch Content
            if item.extracted:
                logger.info(f"Content already extracted for {item.canonical_url}. Skipping fetch.")
            else:
                logger.info(f"Fetching content for {item.canonical_url}")
                raw_content = fetcher.fetch(item.canonical_url)
                
                if not raw_content:
                    logger.warning(f"Failed to fetch content for {item.canonical_url}")
                    continue

                # Extract Content
                logger.info("Extracting content...")
                item.extracted = extractor.extract(raw_content, url=item.canonical_url)
            
            # LLM Analysis
            logger.info("Running LLM classification...")
            item = classifier.run(item)

            if item.should_ignore:
                logger.info(
                    f"Skipping ignored item {item.id} "
                    f"(reason={item.ignore_reason or item.post_subtype or 'n/a'})"
                )
                continue
            
            logger.info("Running LLM summarization...")
            item = summarizer.run(item)
            
            # Save to Knowledge Base
            logger.info("Writing to Knowledge Base...")
            writer.write_item(item)
            
            processed_items.append(item)
            
        except Exception as e:
            logger.error(f"Error processing item {item.id}: {e}", exc_info=True)

    # 4. Update Indices
    if processed_items:
        logger.info("Updating indices...")
        writer.update_indices(processed_items)

    if args.sync_obsidian:
        logger.info("Syncing markdown output to Obsidian...")
        try:
            ObsidianSyncer().run()
        except ObsidianSyncError as e:
            logger.error(f"Obsidian sync failed: {e}")
            sys.exit(1)
        
    logger.info("Done!")

if __name__ == "__main__":
    main()
