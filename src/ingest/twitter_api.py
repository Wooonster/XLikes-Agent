from typing import List
import requests
import os
from datetime import datetime
from ..models import LikedItem, ContentType
from .base import BaseIngester
from ..config import TWITTER_BEARER_TOKEN

class TwitterApiIngester(BaseIngester):
    """
    Ingest likes from Twitter API v2.
    """
    def __init__(self):
        self.bearer_token = TWITTER_BEARER_TOKEN
        if not self.bearer_token:
            raise ValueError("TWITTER_BEARER_TOKEN is not set in environment variables.")
            
        self.headers = {"Authorization": f"Bearer {self.bearer_token}"}
        # Get user ID first or assume passed? usually need user ID.
        # For now, let's assume we fetch authenticated user's likes.
        self.user_id = self._get_me()

    def _get_me(self):
        url = "https://api.twitter.com/2/users/me"
        try:
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()
            return response.json()["data"]["id"]
        except Exception as e:
            print(f"Error fetching user ID: {e}")
            return None

    def fetch_likes(
        self,
        limit: int = 10,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> List[LikedItem]:
        if not self.user_id:
            print("Cannot fetch likes without user ID.")
            return []
            
        url = f"https://api.twitter.com/2/users/{self.user_id}/liked_tweets"
        params = {
            "max_results": min(limit, 100),
            "tweet.fields": "created_at,text,entities,author_id",
            "expansions": "author_id"
        }
        
        items = []
        try:
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            data = response.json()
            
            if "data" in data:
                for tweet in data["data"]:
                    # Extract URL from entities if possible, or construct tweet URL
                    tweet_id = tweet["id"]
                    # Get author username if needed, but for now use generic
                    # user_map = {u["id"]: u["username"] for u in data.get("includes", {}).get("users", [])}
                    # author_id = tweet.get("author_id")
                    # username = user_map.get(author_id, "twitter")
                    
                    source_url = f"https://twitter.com/x/status/{tweet_id}"
                    
                    # Extract links from tweet text
                    urls = tweet.get("entities", {}).get("urls", [])
                    expanded_url = urls[0]["expanded_url"] if urls else source_url
                    
                    # Determine content type based on URL or text
                    content_type = ContentType.TWEET
                    if "arxiv.org" in expanded_url:
                        content_type = ContentType.PAPER
                    elif "youtube.com" in expanded_url:
                        content_type = ContentType.VIDEO
                    elif self._is_x_article_url(expanded_url):
                        content_type = ContentType.ARTICLE
                    elif expanded_url != source_url:
                        content_type = ContentType.BLOG

                    # Use the external link as source if it's not the tweet itself
                    # But user wants "X Likes", so source is tweet, but we might want to fetch the linked content.
                    # The requirement says: "Tweet/Thread/Linked Blog/Paper/PDF"
                    # So if the tweet links to something, that's the content we want.
                    
                    final_url = expanded_url if expanded_url != source_url else source_url

                    item = LikedItem(
                        id=tweet_id,
                        source_url=final_url,
                        liked_at=datetime.fromisoformat(tweet["created_at"].replace("Z", "+00:00")),
                        original_text=tweet["text"],
                        content_type=content_type
                    )
                    if since and item.liked_at.date() < since.date():
                        continue
                    if until and item.liked_at.date() > until.date():
                        continue
                    items.append(item)
                    
        except Exception as e:
            print(f"Error fetching likes from Twitter API: {e}")
            
        return items

    def _is_x_article_url(self, url: str) -> bool:
        return (
            ("x.com" in url or "twitter.com" in url)
            and (
                "/i/article/" in url
                or "/i/articles/" in url
                or "/articles/" in url
            )
        )
