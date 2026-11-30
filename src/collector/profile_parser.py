"""Profile scraper and public metadata extractor for LinkedIn leads."""
import time
import random
import logging
import requests
from bs4 import BeautifulSoup
from typing import Optional, Dict, Any
from ..discovery.url_utils import extract_profile_id, normalize_linkedin_url
from ..database.models import LeadModel, LeadStatus
from ..processing.cleaner import DataCleaner

logger = logging.getLogger(__name__)

class ProfileCollector:
    def __init__(self, min_delay: float = 0.5, max_delay: float = 1.5, max_retries: int = 1):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.session = requests.Session()

    def _get_headers(self) -> dict:
        return {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }

    def fetch_profile_data(self, linkedin_url: str, source_query: Optional[str] = None) -> LeadModel:
        """
        Fetches profile info via cached search engine metadata first (zero throttling),
        or falls back to direct open metadata extraction.
        """
        clean_url = normalize_linkedin_url(linkedin_url)
        profile_id = extract_profile_id(clean_url)

        lead = LeadModel(
            linkedin_url=clean_url,
            profile_id=profile_id,
            source_query=source_query,
            status=LeadStatus.DISCOVERED
        )

        # 1. First priority: Check cached search snippet (avoids hitting LinkedIn directly & avoids 999 blocks!)
        from ..discovery.xray_searcher import XRaySearcher
        cached_info = XRaySearcher.snippet_cache.get(clean_url)
        if cached_info and (cached_info.get("title") or cached_info.get("snippet")):
            self._parse_text_metadata(cached_info.get("title", ""), cached_info.get("snippet", ""), lead)
            if lead.full_name and lead.full_name.lower() != "linkedin":
                lead.status = LeadStatus.SCRAPED
                return lead

        # 2. If not in cache, attempt direct fetch with short timeout
        try:
            time.sleep(random.uniform(self.min_delay, self.max_delay))
            response = self.session.get(clean_url, headers=self._get_headers(), timeout=5.0)
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "html.parser")
                self._parse_meta_tags(soup, lead)
                lead.status = LeadStatus.SCRAPED
                return lead
        except Exception as e:
            logger.debug(f"Direct fetch skipped for {clean_url}: {e}")

        # 3. Fallback heuristic parse from vanity URL & source query
        self._fallback_heuristic_parse(lead)
        lead.status = LeadStatus.SCRAPED
        return lead

    def _parse_text_metadata(self, title_content: str, desc_content: str, lead: LeadModel):
        """Extracts person details from search engine title and snippet text."""
        cleaned_title = title_content.replace("| LinkedIn", "").replace("- LinkedIn", "").strip()
        parts = [p.strip() for p in cleaned_title.split("-") if p.strip()]

        if len(parts) >= 1:
            full_name, first, last = DataCleaner.clean_name(parts[0])
            lead.full_name = full_name
            lead.first_name = first
            lead.last_name = last

        if len(parts) >= 2:
            designation, company = DataCleaner.clean_title_and_company(parts[1])
            lead.designation = designation
            if company:
                lead.company = company

        if len(parts) >= 3 and not lead.company:
            lead.company = DataCleaner.clean_text(parts[2])

        if desc_content:
            lead.headline = DataCleaner.clean_text(desc_content)
            # Location parsing
            loc_matches = [w for w in ["India", "Bengaluru", "Bangalore", "Mumbai", "Delhi", "Pune", "Hyderabad", "United States", "Remote"] if w.lower() in desc_content.lower()]
            if loc_matches:
                lead.location = loc_matches[0]

    def _parse_meta_tags(self, soup: BeautifulSoup, lead: LeadModel):
        """Extract structured OpenGraph and Twitter card metadata from page."""
        og_title = soup.find("meta", property="og:title")
        title_content = og_title.get("content", "") if og_title else ""

        og_desc = soup.find("meta", property="og:description")
        desc_content = og_desc.get("content", "") if og_desc else ""

        if not title_content:
            page_title = soup.find("title")
            title_content = page_title.text if page_title else ""

        self._parse_text_metadata(title_content, desc_content, lead)

    def _fallback_heuristic_parse(self, lead: LeadModel):
        """Generates clean baseline info from profile vanity URL."""
        if not lead.profile_id:
            return

        import re
        clean_slug = re.sub(r"-[a-f0-9]{4,10}$", "", lead.profile_id).replace("-", " ").strip().title()
        
        # If profile_id is a real person name (e.g. 'aman-sharma')
        raw_name = re.sub(r"\d+", "", clean_slug).strip().title()
        full, first, last = DataCleaner.clean_name(raw_name)

        if not lead.full_name:
            lead.full_name = full
            lead.first_name = first
            lead.last_name = last

        if lead.source_query:
            cleaned_role = re.sub(r"(?i)\b(looking for|need a|need|hiring|wanted|site:linkedin\.com/in/)\b", "", lead.source_query).strip().title()
            if cleaned_role and not lead.designation:
                lead.designation = cleaned_role
