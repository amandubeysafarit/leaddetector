"""LinkedIn URL normalization and vanity ID extraction."""
import re
from urllib.parse import urlparse, urlunparse

LINKEDIN_PROFILE_REGEX = re.compile(
    r"https?://(?:[a-zA-Z0-9-]+\.)?linkedin\.com/in/([a-zA-Z0-9_-]+)/?",
    re.IGNORECASE
)

def is_linkedin_profile_url(url: str) -> bool:
    """Check whether a URL is a valid personal LinkedIn profile URL."""
    if not url:
        return False
    return bool(LINKEDIN_PROFILE_REGEX.search(url.strip()))

def normalize_linkedin_url(url: str) -> str:
    """
    Cleans URL parameters, tracking tokens, and normalizes format to:
    https://www.linkedin.com/in/<vanity_id>/
    """
    if not url:
        return ""
    
    clean_url = url.strip()
    match = LINKEDIN_PROFILE_REGEX.search(clean_url)
    if match:
        vanity_id = match.group(1).rstrip("/")
        return f"https://www.linkedin.com/in/{vanity_id}/"
    
    # Fallback stripping query params
    parsed = urlparse(clean_url)
    normalized = urlunparse((parsed.scheme, parsed.netloc, parsed.path.rstrip('/') + '/', '', '', ''))
    return normalized

def extract_profile_id(url: str) -> str:
    """Extract vanity username or identifier from LinkedIn profile URL."""
    if not url:
        return ""
    match = LINKEDIN_PROFILE_REGEX.search(url.strip())
    if match:
        return match.group(1).rstrip("/").lower()
    return ""
