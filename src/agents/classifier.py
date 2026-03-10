from pathlib import Path
from typing import Dict, Iterable, List
from ..models import LikedItem, ContentType, Intent, Priority
from .base import BaseAgent
from ..config import TAGS_KEEP_FILE


def _normalize_tag_value(value: str) -> str:
    return value.strip().removesuffix(".md")


def _load_keep_tags(path: Path) -> Dict[str, str]:
    if not path.exists():
        return {}

    lookup: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        tag = _normalize_tag_value(line)
        if not tag:
            continue
        lookup[tag.casefold()] = tag
    return lookup


KEEP_TAG_LOOKUP = _load_keep_tags(TAGS_KEEP_FILE)

class ClassifierAgent(BaseAgent):
    """
    Classifies the content into tags, categories, intent, and priority.
    """
    
    SYSTEM_PROMPT = """
    You are an intelligent assistant that classifies X likes content.
    First round classification:
    - x_primary_type: One of ["post", "article"].

    If x_primary_type is "post", classify post_subtype as one of:
    - "normal_post"
    - "comment_or_reply"
    - "paper_or_project_reco"
    - "course_teaching"
    - "release"  (model/tool/project release)

    Always output JSON with these fields:
    - x_primary_type
    - post_subtype
    - should_ignore (true for comment/reply posts, otherwise false)
    - ignore_reason
    - tags: concise tags only
    - category
    - intent: one of ["read", "implement", "cite", "share"]
    - priority: one of ["P0", "P1", "P2"]
    - content_type: one of ["tweet", "thread", "blog", "long_blog", "article", "paper", "video", "comment", "unknown"]
    - ai_topics: subset of ["LLM", "RAG", "Agent", "Prompt Engineering", "Fine-tuning",
      "Alignment", "Evaluation", "MLOps", "Inference Optimization", "Multimodal",
      "Vision", "Speech", "Data Engineering", "RL", "AI Product"]

    Extra structured fields (fill when available, otherwise null/[]):
    - paper_title
    - paper_links: list of arXiv/paper/project links
    - project_name
    - project_url
    - model_page_url
    - technical_report_url
    - repo_url

    Rules:
    - X Article URLs should be classified as x_primary_type="article".
    - Post replies/comments should be post_subtype="comment_or_reply" and should_ignore=true.
    - Paper/project recommendation posts should include paper_title/paper_links when possible.
    - Course teaching posts should include paper_links if educational links are present.
    - Release posts should populate release links when possible.
    """

    def _filter_tags(self, tags: Iterable[str]) -> List[str]:
        cleaned: List[str] = []
        seen = set()

        for raw_tag in tags or []:
            if not isinstance(raw_tag, str):
                continue

            normalized = _normalize_tag_value(raw_tag)
            if not normalized:
                continue

            tag_key = normalized.casefold()
            if KEEP_TAG_LOOKUP:
                if tag_key not in KEEP_TAG_LOOKUP:
                    continue
                final_tag = KEEP_TAG_LOOKUP[tag_key]
            else:
                final_tag = normalized

            final_key = final_tag.casefold()
            if final_key in seen:
                continue
            seen.add(final_key)
            cleaned.append(final_tag)

        return cleaned

    def run(self, item: LikedItem) -> LikedItem:
        # Prepare input for LLM
        content_snippet = item.original_text or ""
        if item.extracted:
            content_snippet += f"\nTitle: {item.extracted.title}\nContent: {item.extracted.content_text[:2000]}"
            
        user_prompt = f"Source URL: {item.source_url}\n\nContent:\n{content_snippet}"
        
        result = self.llm.generate_json(self.SYSTEM_PROMPT, user_prompt, model=self.model)
        
        if result:
            item.tags = self._filter_tags(result.get("tags", []))
            item.category = result.get("category")
            item.intent = self._safe_intent(result.get("intent", "read"))
            item.priority = self._safe_priority(result.get("priority", "P1"))
            item.content_type = self._safe_content_type(result.get("content_type", "unknown"))
            item.ai_topics = result.get("ai_topics", []) or []
            item.x_primary_type = self._safe_x_primary_type(result.get("x_primary_type"))
            item.post_subtype = self._safe_post_subtype(result.get("post_subtype"))
            item.should_ignore = self._safe_bool(result.get("should_ignore", False))
            item.ignore_reason = result.get("ignore_reason")
            item.paper_title = result.get("paper_title")
            item.paper_links = self._safe_str_list(result.get("paper_links"))
            item.project_name = result.get("project_name")
            item.project_url = self._safe_optional_str(result.get("project_url"))
            item.model_page_url = self._safe_optional_str(result.get("model_page_url"))
            item.technical_report_url = self._safe_optional_str(result.get("technical_report_url"))
            item.repo_url = self._safe_optional_str(result.get("repo_url"))

            if item.content_type not in {ContentType.PAPER, ContentType.BLOG, ContentType.LONG_BLOG, ContentType.ARTICLE}:
                item.ai_topics = []

            # Ingester-level comment detection should always be ignored.
            if item.content_type == ContentType.COMMENT:
                item.should_ignore = True
                if not item.ignore_reason:
                    item.ignore_reason = "Detected as comment/reply"
                if not item.post_subtype:
                    item.post_subtype = "comment_or_reply"
            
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

    def _safe_x_primary_type(self, value) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = value.strip().lower()
        return normalized if normalized in {"post", "article"} else None

    def _safe_post_subtype(self, value) -> str | None:
        if not isinstance(value, str):
            return None
        normalized = value.strip().lower()
        valid = {
            "normal_post",
            "comment_or_reply",
            "paper_or_project_reco",
            "course_teaching",
            "release",
        }
        return normalized if normalized in valid else None

    def _safe_bool(self, value) -> bool:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "y"}
        if isinstance(value, (int, float)):
            return value != 0
        return False

    def _safe_str_list(self, value) -> List[str]:
        if not isinstance(value, list):
            return []
        output: List[str] = []
        seen = set()
        for item in value:
            if not isinstance(item, str):
                continue
            text = item.strip()
            if not text:
                continue
            if text in seen:
                continue
            seen.add(text)
            output.append(text)
        return output

    def _safe_optional_str(self, value):
        if not isinstance(value, str):
            return None
        text = value.strip()
        return text if text else None
