import io
from typing import Optional, Union
from bs4 import BeautifulSoup
from readability import Document
from pypdf import PdfReader
from ..models import ExtractedContent

class ContentExtractor:
    def extract(self, content: Union[str, bytes], url: str = "") -> ExtractedContent:
        """
        Extract content from HTML or PDF.
        """
        if isinstance(content, bytes):
            # Assume PDF if bytes, or check header
            if content.startswith(b"%PDF"):
                return self._extract_pdf(content)
            else:
                # Try to decode as string
                try:
                    text_content = content.decode('utf-8')
                    return self._extract_html(text_content, url)
                except UnicodeDecodeError:
                    # Fallback or error
                    return ExtractedContent(content_text="[Binary content not supported]")
        else:
            return self._extract_html(content, url)

    def _extract_html(self, html: str, url: str) -> ExtractedContent:
        try:
            doc = Document(html)
            title = doc.title()
            summary = doc.summary()
            
            # Clean summary HTML to text
            soup = BeautifulSoup(summary, "html.parser")
            text = soup.get_text(separator="\n", strip=True)
            
            return ExtractedContent(
                title=title,
                content_text=text,
                content_html=summary
            )
        except Exception as e:
            print(f"Error extracting HTML: {e}")
            return ExtractedContent(content_text="")

    def _extract_pdf(self, content: bytes) -> ExtractedContent:
        try:
            reader = PdfReader(io.BytesIO(content))
            text = ""
            for page in reader.pages:
                text += page.extract_text() + "\n"
                
            # Try to get metadata
            meta = reader.metadata
            title = meta.title if meta else None
            author = meta.author if meta else None
            
            return ExtractedContent(
                title=title,
                author=author,
                content_text=text
            )
        except Exception as e:
            print(f"Error extracting PDF: {e}")
            return ExtractedContent(content_text="")
