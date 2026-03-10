from ..models import LikedItem
from .base import BaseAgent

class SummarizerAgent(BaseAgent):
    """
    Summarizes content and extracts key takeaways.
    """
    
    SYSTEM_PROMPT = """
    You are an intelligent summarizer for X likes content.
    Return JSON only.

    Always include:
    - summary: concise TL;DR
    - key_takeaways: list of 2-5 points

    Optional fields when relevant:
    - abstract: concise abstract (especially for article)
    - keywords: list of around 5 keywords
    - paper_title
    - paper_links
    - project_name
    - project_url
    - model_page_url
    - technical_report_url
    - repo_url
    """

    def run(self, item: LikedItem) -> LikedItem:
        if not item.extracted:
            return item
        if item.should_ignore:
            return item

        content_text = item.extracted.content_text
        if len(content_text) > 6000:
            content_text = content_text[:6000] + "..."

        task = self._build_task_instruction(item)
        user_prompt = (
            f"X Primary Type: {item.x_primary_type or 'unknown'}\n"
            f"Post Subtype: {item.post_subtype or 'none'}\n"
            f"Source URL: {item.source_url}\n"
            f"Task:\n{task}\n\n"
            f"Title: {item.extracted.title}\n"
            f"Content:\n{content_text}"
        )
        
        result = self.llm.generate_json(self.SYSTEM_PROMPT, user_prompt, model=self.model)
        
        if result:
            summary = result.get("summary")
            item.llm_summary = summary if isinstance(summary, str) else item.llm_summary
            item.key_takeaways = self._safe_str_list(result.get("key_takeaways"), max_items=5)
            item.abstract = self._safe_optional_str(result.get("abstract"))
            item.keywords = self._safe_str_list(result.get("keywords"), max_items=5)
            item.paper_title = self._safe_optional_str(result.get("paper_title")) or item.paper_title
            item.paper_links = self._safe_str_list(result.get("paper_links"), max_items=8) or item.paper_links
            item.project_name = self._safe_optional_str(result.get("project_name")) or item.project_name
            item.project_url = self._safe_optional_str(result.get("project_url")) or item.project_url
            item.model_page_url = self._safe_optional_str(result.get("model_page_url")) or item.model_page_url
            item.technical_report_url = self._safe_optional_str(result.get("technical_report_url")) or item.technical_report_url
            item.repo_url = self._safe_optional_str(result.get("repo_url")) or item.repo_url
            item.actionable_items = []

            if item.x_primary_type == "article":
                if not item.abstract:
                    item.abstract = item.llm_summary
                if not item.keywords:
                    # Light fallback so article always has some searchable keywords.
                    item.keywords = self._safe_str_list(item.tags, max_items=5)
            
        return item

    def _build_task_instruction(self, item: LikedItem) -> str:
        if item.x_primary_type == "article":
            return (
                "Generate an abstract and around 5 keywords for this article. "
                "Also provide a concise summary and key takeaways."
            )

        subtype = item.post_subtype or "normal_post"
        if subtype == "paper_or_project_reco":
            return (
                "Summarize this recommendation post. Extract paper/project title and links "
                "(arXiv/paper/project page) if present."
            )
        if subtype == "course_teaching":
            return (
                "Summarize this teaching/course post. Extract educational links and paper title "
                "when available."
            )
        if subtype == "release":
            return (
                "Summarize this release post and extract structured links: project_url, "
                "model_page_url, technical_report_url, repo_url, plus project_name."
            )
        return "Provide a concise summary for this post with key takeaways."

    def _safe_optional_str(self, value):
        if not isinstance(value, str):
            return None
        text = value.strip()
        return text if text else None

    def _safe_str_list(self, value, max_items: int = 5):
        if not isinstance(value, list):
            return []
        output = []
        seen = set()
        for item in value:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text:
                continue
            key = text.casefold()
            if key in seen:
                continue
            seen.add(key)
            output.append(text)
            if len(output) >= max_items:
                break
        return output
