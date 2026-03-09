import random
from typing import List
from datetime import datetime
from ..models import LikedItem, ContentType, Priority
from .base import BaseIngester

class MockIngester(BaseIngester):
    """
    Mock implementation of data ingestion for testing.
    """
    
    def fetch_likes(
        self,
        limit: int = 10,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> List[LikedItem]:
        print(f"Fetching {limit} mock likes...")
        
        mock_data = [
            {
                "id": "1234567890",
                "source_url": "https://twitter.com/user/status/1234567890",
                "liked_at": datetime.now(),
                "original_text": "Check out this amazing paper on LLMs: https://arxiv.org/abs/2301.00001",
                "content_type": ContentType.TWEET
            },
            {
                "id": "0987654321",
                "source_url": "https://twitter.com/another_user/status/0987654321",
                "liked_at": datetime.now(),
                "original_text": "Interesting blog post about Python performance: https://realpython.com/python-performance/",
                "content_type": ContentType.BLOG
            },
             {
                "id": "1122334455",
                "source_url": "https://twitter.com/tech_guru/status/1122334455",
                "liked_at": datetime.now(),
                "original_text": "Just deployed my first agent! #AI #Agents",
                "content_type": ContentType.TWEET
            }
        ]
        
        # Return limit number of items, cycling if needed
        items = []
        for i in range(limit):
            data = mock_data[i % len(mock_data)].copy()
            # Unique ID for each item
            data["id"] = f"{data['id']}_{i}"
            items.append(LikedItem(**data))
            
        if since or until:
            filtered = []
            for item in items:
                d = item.liked_at.date()
                if since and d < since.date():
                    continue
                if until and d > until.date():
                    continue
                filtered.append(item)
            return filtered

        return items
