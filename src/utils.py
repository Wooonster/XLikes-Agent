import hashlib
import re
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

def generate_content_id(url: str, prefix: str = "") -> str:
    """
    Generate a content ID from a URL using SHA-256 hash.
    """
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()
    if prefix:
        return f"{prefix}_{url_hash}"
    return url_hash

def normalize_url(url: str) -> str:
    """
    Normalize URL by removing tracking parameters.
    """
    parsed = urlparse(url)
    query_params = parse_qs(parsed.query)
    
    # Common tracking parameters to remove
    tracking_params = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "t", "s"]
    
    clean_params = {k: v for k, v in query_params.items() if k not in tracking_params}
    
    # Reconstruct URL
    clean_query = urlencode(clean_params, doseq=True)
    clean_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, clean_query, parsed.fragment))
    
    return clean_url

def is_twitter_url(url: str) -> bool:
    return "twitter.com" in url or "x.com" in url

def extract_tweet_id(url: str) -> str:
    """
    Extract tweet ID from a Twitter URL.
    """
    match = re.search(r"status/(\d+)", url)
    if match:
        return match.group(1)
    return None
