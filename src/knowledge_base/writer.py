from pathlib import Path
from datetime import datetime
from typing import List
import re
from ..models import LikedItem
from ..config import OUTPUT_DIR

class KnowledgeBaseWriter:
    def __init__(self, output_dir: Path = OUTPUT_DIR):
        self.output_dir = output_dir
        self.items_dir = output_dir / "items"
        self.tags_dir = output_dir / "tags"
        self.weekly_dir = output_dir / "weekly"
        self._ensure_dirs()

    def _ensure_dirs(self):
        for d in [self.output_dir, self.items_dir, self.tags_dir, self.weekly_dir]:
            d.mkdir(parents=True, exist_ok=True)

    def write_item(self, item: LikedItem):
        """
        Write a single item to a Markdown file.
        """
        self._ensure_dirs()
        filepath = self._item_filepath(item)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        content = self._format_item_markdown(item)
        
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)
            
        print(f"Written item: {filepath}")

    def update_indices(self, items: List[LikedItem]):
        """
        Update tag indices and weekly digest.
        """
        self._ensure_dirs()
        self._update_tag_index(items)
        self._update_weekly_digest(items)
        self._update_main_index(items)

    def _item_filename(self, item: LikedItem) -> str:
        date_prefix = item.liked_at.strftime("%Y-%m-%d")
        if item.x_primary_type == "article":
            article_title = item.extracted.title if item.extracted and item.extracted.title else ""
            slug = self._slugify(article_title)
            if slug:
                return f"{date_prefix}-{slug}-{item.id}.md"
        return f"{date_prefix}-{item.id}.md"

    def _slugify(self, value: str, max_len: int = 80) -> str:
        if not value:
            return ""
        normalized = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
        return normalized[:max_len].strip("-")

    def _item_rel_path(self, item: LikedItem) -> Path:
        # Store items by year/month for easier browsing and lower directory fanout.
        return Path("items") / item.liked_at.strftime("%Y") / item.liked_at.strftime("%m") / self._item_filename(item)

    def _item_filepath(self, item: LikedItem) -> Path:
        return self.output_dir / self._item_rel_path(item)

    def _format_item_markdown(self, item: LikedItem) -> str:
        extracted = item.extracted
        title = extracted.title if extracted and extracted.title else f"Liked Item {item.id}"
        content_type = item.content_type.value if hasattr(item.content_type, "value") else str(item.content_type)
        priority = item.priority.value if hasattr(item.priority, "value") else str(item.priority)
        intent = item.intent.value if hasattr(item.intent, "value") else str(item.intent)
        
        md = f"# {title}\n\n"
        md += f"**Source:** [{item.source_url}]({item.source_url})\n"
        md += f"**Date:** {item.liked_at.strftime('%Y-%m-%d %H:%M')}\n"
        md += f"**Type:** {content_type}\n"
        if item.x_primary_type:
            md += f"**X Primary Type:** {item.x_primary_type}\n"
        if item.post_subtype:
            md += f"**Post Subtype:** {item.post_subtype}\n"
        md += f"**Priority:** {priority}\n"
        md += f"**Intent:** {intent}\n"
        
        if item.tags:
            md += f"**Tags:** {', '.join([f'[[{tag}]]' for tag in item.tags])}\n"

        if item.ai_topics:
            md += f"**AI Topics:** {', '.join([f'[[{topic}]]' for topic in item.ai_topics])}\n"
            
        md += "\n---\n\n"

        if item.abstract:
            md += "## Abstract\n\n"
            md += f"{item.abstract}\n\n"

        if item.keywords:
            md += "## Keywords\n\n"
            md += ", ".join([f"`{k}`" for k in item.keywords]) + "\n\n"
        
        if item.llm_summary:
            md += "## Summary\n\n"
            md += f"{item.llm_summary}\n\n"
            
        if item.key_takeaways:
            md += "## Key Takeaways\n\n"
            for point in item.key_takeaways:
                md += f"- {point}\n"
            md += "\n"

        if item.paper_title or item.paper_links:
            md += "## Paper/Project Reference\n\n"
            if item.paper_title:
                md += f"- Title: {item.paper_title}\n"
            for link in item.paper_links:
                md += f"- Link: {link}\n"
            md += "\n"

        if any([item.project_name, item.project_url, item.model_page_url, item.technical_report_url, item.repo_url]):
            md += "## Release Info\n\n"
            if item.project_name:
                md += f"- Name: {item.project_name}\n"
            if item.project_url:
                md += f"- Project URL: {item.project_url}\n"
            if item.model_page_url:
                md += f"- Model Page: {item.model_page_url}\n"
            if item.technical_report_url:
                md += f"- Technical Report: {item.technical_report_url}\n"
            if item.repo_url:
                md += f"- Repo: {item.repo_url}\n"
            md += "\n"
            
        if extracted and extracted.content_text:
            md += "## Original Content\n\n"
            # Truncate if too long? Or keep all?
            # User wants "沉淀成可检索的 Markdown", so full content is good but maybe collapsed
            md += "<details>\n<summary>Click to expand full content</summary>\n\n"
            md += extracted.content_text
            md += "\n</details>\n"
            
        return md

    def _update_tag_index(self, items: List[LikedItem]):
        # Read existing tag map or just append?
        # For simplicity, we rewrite tag files for now (inefficient for large scale but fine for MVP)
        # But wait, we only have the current batch of items. We need to read all items or just append.
        # Let's just append links to tag files.
        
        for item in items:
            for tag in item.tags:
                tag_file = self.tags_dir / f"{tag}.md"
                # Check if file exists, if not create header
                if not tag_file.exists():
                    with open(tag_file, "w", encoding="utf-8") as f:
                        f.write(f"# Tag: {tag}\n\n")
                
                # Append item link
                item_rel_link = (Path("..") / self._item_rel_path(item)).as_posix()
                link = f"- [{item.extracted.title if item.extracted and item.extracted.title else item.id}]({item_rel_link})\n"
                
                with open(tag_file, "a", encoding="utf-8") as f:
                    f.write(link)

    def _update_weekly_digest(self, items: List[LikedItem]):
        # Group by week
        # Implementation simplified: just append to current week file
        current_week = datetime.now().strftime("%Y-W%W")
        weekly_file = self.weekly_dir / f"{current_week}.md"
        
        if not weekly_file.exists():
             with open(weekly_file, "w", encoding="utf-8") as f:
                f.write(f"# Weekly Digest: {current_week}\n\n")
        
        with open(weekly_file, "a", encoding="utf-8") as f:
            for item in items:
                item_rel_link = (Path("..") / self._item_rel_path(item)).as_posix()
                title = item.extracted.title if item.extracted and item.extracted.title else item.id
                summary = item.llm_summary if item.llm_summary else "No summary available."
                
                f.write(f"## [{title}]({item_rel_link})\n")
                f.write(f"**Tags:** {', '.join(item.tags)}\n")
                f.write(f"{summary}\n\n")

    def _update_main_index(self, items: List[LikedItem]):
        # Main README with recent items
        readme = self.output_dir / "README.md"
        
        # We can't easily prepend to a file without reading it.
        # For now, let's just append to a "Recent Items" section or similar.
        # But a better approach for a Knowledge Base is to have a structured index.
        pass # Skipping for MVP to avoid complexity of rewriting README
