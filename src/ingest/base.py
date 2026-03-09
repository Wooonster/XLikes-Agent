from abc import ABC, abstractmethod
from typing import List
from datetime import datetime
from ..models import LikedItem

class BaseIngester(ABC):
    """
    Abstract base class for data ingestion.
    """
    
    @abstractmethod
    def fetch_likes(
        self,
        limit: int = 10,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> List[LikedItem]:
        pass
