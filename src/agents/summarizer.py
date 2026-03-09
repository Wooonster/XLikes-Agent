from typing import List, Dict
from ..models import LikedItem, ContentType, Intent, Priority
from .base import BaseAgent

class SummarizerAgent(BaseAgent):
    """
    Summarizes content and extracts key takeaways.
    """
    
    SYSTEM_PROMPT = """
    You are an intelligent summarizer.
    Provide a concise summary of the content, highlighting the main points.
    
    Output JSON format:
    - summary: A short TL;DR paragraph.
    - key_takeaways: A list of 3-5 bullet points.
    - actionable_items: A list of things to try or implement (if applicable).
    """

    def run(self, item: LikedItem) -> LikedItem:
        if not item.extracted:
            return item

        content_text = item.extracted.content_text
        if len(content_text) > 4000:
            content_text = content_text[:4000] + "..."
            
        user_prompt = f"Title: {item.extracted.title}\nContent:\n{content_text}"
        
        result = self.llm.generate_json(self.SYSTEM_PROMPT, user_prompt, model=self.model)
        
        if result:
            item.llm_summary = result.get("summary")
            item.key_takeaways = result.get("key_takeaways", [])
            item.actionable_items = result.get("actionable_items", [])
            
        return item
