from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from enum import Enum
from datetime import datetime

class ContentType(str, Enum):
    TWEET = "tweet"
    THREAD = "thread"
    BLOG = "blog"
    LONG_BLOG = "long_blog"
    ARTICLE = "article"
    PAPER = "paper"
    VIDEO = "video"
    COMMENT = "comment"
    UNKNOWN = "unknown"

class Intent(str, Enum):
    READ = "read"
    IMPLEMENT = "implement"
    CITE = "cite"
    SHARE = "share"

class Priority(str, Enum):
    P0 = "P0"  # Urgent / Must Read
    P1 = "P1"  # Important
    P2 = "P2"  # Casual

class ExtractedContent(BaseModel):
    """
    Extracted content from a URL or tweet.
    """
    title: Optional[str] = None
    author: Optional[str] = None
    content_text: str = ""
    content_html: Optional[str] = None
    summary: Optional[str] = None
    keywords: List[str] = Field(default_factory=list)
    pdf_path: Optional[str] = None
    snapshot_path: Optional[str] = None

class LikedItem(BaseModel):
    """
    Represents a liked item (tweet, link, etc.)
    """
    id: str  # Unique ID (tweet_id or hash)
    source_url: str
    liked_at: datetime = Field(default_factory=datetime.now)
    original_text: Optional[str] = None  # Tweet text or link description
    
    # Enriched fields
    canonical_url: Optional[str] = None
    content_type: ContentType = ContentType.UNKNOWN
    
    # Extracted Content
    extracted: Optional[ExtractedContent] = None
    
    # LLM Analysis
    tags: List[str] = Field(default_factory=list)
    category: Optional[str] = None
    intent: Intent = Intent.READ
    priority: Priority = Priority.P1
    x_primary_type: Optional[str] = None  # "post" or "article"
    post_subtype: Optional[str] = None  # normal_post/comment_or_reply/paper_or_project_reco/course_teaching/release
    should_ignore: bool = False
    ignore_reason: Optional[str] = None
    llm_summary: Optional[str] = None
    abstract: Optional[str] = None
    keywords: List[str] = Field(default_factory=list)
    key_takeaways: List[str] = Field(default_factory=list)
    actionable_items: List[str] = Field(default_factory=list)
    paper_title: Optional[str] = None
    paper_links: List[str] = Field(default_factory=list)
    project_name: Optional[str] = None
    project_url: Optional[str] = None
    model_page_url: Optional[str] = None
    technical_report_url: Optional[str] = None
    repo_url: Optional[str] = None
    # Fine-grained AI taxonomy (for paper/long_blog/article/blog).
    ai_topics: List[str] = Field(default_factory=list)
    
    class Config:
        use_enum_values = True
