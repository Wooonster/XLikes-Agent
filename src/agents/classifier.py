from typing import Dict
from ..models import LikedItem, ContentType, Intent, Priority
from .base import BaseAgent

class ClassifierAgent(BaseAgent):
    """
    Classifies the content into tags, categories, intent, and priority.
    """
    
    SYSTEM_PROMPT = """
    You are an intelligent assistant that classifies content.
    Analyze the provided content (text, title, summary) and extract the following metadata in JSON format:
    - tags: List of relevant tags (e.g., "LLM", "Python", "Infrastructure", "Productivity").
    - category: Main category (e.g., "AI", "Engineering", "Design", "Business").
    - intent: One of ["read", "implement", "cite", "share"].
    - priority: One of ["P0", "P1", "P2"].
    - content_type: One of ["tweet", "thread", "blog", "article", "paper", "video", "comment", "unknown"].
    - ai_topics: Fine-grained AI technical topics for paper/article/blog only.
      Use a subset of: ["LLM", "RAG", "Agent", "Prompt Engineering", "Fine-tuning",
      "Alignment", "Evaluation", "MLOps", "Inference Optimization", "Multimodal",
      "Vision", "Speech", "Data Engineering", "RL", "AI Product"].
      Return [] when the content is not AI-related or not in those three content types.
    
    Consider the source URL and content length to help determine content_type.
    Rules:
    - Use "paper" for research papers, preprints, or academic-style publications.
    - Use "article" for X Article content (e.g. x.com/.../articles/...).
    - Use "blog" for shorter standard posts.
    - Use "thread" for multi-post X thread.
    - Use "comment" for replies/discussion comments.
    """

    def run(self, item: LikedItem) -> LikedItem:
        # Prepare input for LLM
        content_snippet = item.original_text or ""
        if item.extracted:
            content_snippet += f"\nTitle: {item.extracted.title}\nContent: {item.extracted.content_text[:2000]}"
            
        user_prompt = f"Source URL: {item.source_url}\n\nContent:\n{content_snippet}"
        
        result = self.llm.generate_json(self.SYSTEM_PROMPT, user_prompt, model=self.model)
        
        if result:
            item.tags = result.get("tags", [])
            item.category = result.get("category")
            item.intent = self._safe_intent(result.get("intent", "read"))
            item.priority = self._safe_priority(result.get("priority", "P1"))
            item.content_type = self._safe_content_type(result.get("content_type", "unknown"))
            item.ai_topics = result.get("ai_topics", []) or []

            # Legacy support: map deprecated long_blog to article.
            if item.content_type == ContentType.LONG_BLOG:
                item.content_type = ContentType.ARTICLE

            if item.content_type not in {ContentType.PAPER, ContentType.BLOG, ContentType.ARTICLE}:
                item.ai_topics = []
            
        return item

    def _safe_content_type(self, value: str):
        try:
            return ContentType(value)
        except Exception:
            return ContentType.UNKNOWN

    def _safe_intent(self, value: str):
        try:
            return Intent(value)
        except Exception:
            return Intent.READ

    def _safe_priority(self, value: str):
        try:
            return Priority(value)
        except Exception:
            return Priority.P1
