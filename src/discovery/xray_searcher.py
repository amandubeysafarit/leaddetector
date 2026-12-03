"""Safe LinkedIn lead discovery engine using search engines and public discovery."""
import base64
import logging
import random
import re
import time
from typing import Dict, List, Optional
from urllib.parse import quote_plus, unquote

import requests
from bs4 import BeautifulSoup

from .input_parser import SearchTarget
from .url_utils import is_linkedin_profile_url, normalize_linkedin_url

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
]


class XRaySearcher:
    # Class-level cache for search snippet metadata so profile collector doesn't have to hit LinkedIn directly
    snippet_cache: Dict[str, Dict[str, str]] = {}

    def __init__(self, min_delay: float = 1.0, max_delay: float = 2.0):
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.session = requests.Session()

    def _get_headers(self) -> dict:
        return {
            "User-Agent": random.choice(USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate",
            "DNT": "1",
        }

    def _extract_real_linkedin_url(self, href: str) -> Optional[str]:
        """Extracts and validates a real LinkedIn profile URL from search engine redirect links."""
        if not href:
            return None

        # Bing base64 redirect format: ...&u=a1<base64>
        if "bing.com/ck/a" in href or "u=a1" in href:
            m = re.search(r"[?&]u=a1([a-zA-Z0-9_\-=]+)", href)
            if m:
                b64 = m.group(1).replace("-", "+").replace("_", "/")
                b64 += "=" * ((4 - len(b64) % 4) % 4)
                try:
                    href = base64.b64decode(b64).decode("utf-8", errors="ignore")
                except Exception:
                    pass

        # Yahoo redirect format: .../RU=https%3a%2f%2fwww.linkedin.com%2fin%2fusername%2f/...
        if "RU=" in href:
            match = re.search(r"RU=(https%3a%2f%2f[^/&]*linkedin\.com%2fin%2f[^/&]+)", href, re.IGNORECASE)
            if match:
                href = unquote(match.group(1))

        # DuckDuckGo redirect format: .../uddg=https%3A%2F%2Fwww.linkedin.com%2Fin%2Fusername...
        if "uddg=" in href:
            href = unquote(href.split("uddg=")[-1].split("&")[0])

        if is_linkedin_profile_url(href):
            return normalize_linkedin_url(href)
        return None

    def _record_result(self, raw_url: str, title: str, snippet: str, found: List[str], limit: int) -> bool:
        """Validates, caches metadata, and appends a unique LinkedIn URL. Returns True if limit reached."""
        real_url = self._extract_real_linkedin_url(raw_url)
        if real_url and real_url not in found:
            self.snippet_cache[real_url] = {"title": (title or "").strip(), "snippet": (snippet or "").strip()}
            found.append(real_url)
        return len(found) >= limit

    def search_yahoo(self, query: str, limit: int = 15) -> List[str]:
        """Searches Yahoo Search for real LinkedIn profile URLs."""
        found: List[str] = []
        try:
            url = f"https://search.yahoo.com/search?p={quote_plus(query)}&n=20"
            resp = self.session.get(url, headers=self._get_headers(), timeout=10.0)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                results = soup.find_all("div", class_=re.compile(r"algo|Sr|compText")) or soup.find_all("li")
                for r in results:
                    a_tag = r.find("a", href=True)
                    if not a_tag:
                        continue
                    snippet_tag = r.find("p") or r.find("span")
                    snippet = snippet_tag.text.strip() if snippet_tag else ""
                    if self._record_result(a_tag["href"], a_tag.text, snippet, found, limit):
                        break
        except Exception as e:
            logger.debug(f"Yahoo search error for '{query}': {e}")
        return found

    def search_bing(self, query: str, limit: int = 15) -> List[str]:
        """Searches Bing for real LinkedIn profile URLs."""
        found: List[str] = []
        try:
            url = f"https://www.bing.com/search?q={quote_plus(query)}"
            resp = self.session.get(url, headers=self._get_headers(), timeout=10.0)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                for item in soup.find_all("li", class_="b_algo"):
                    h2_a = item.find("h2").find("a", href=True) if item.find("h2") else None
                    if not h2_a:
                        continue
                    p_tag = item.find("p")
                    snippet = p_tag.text.strip() if p_tag else ""
                    if self._record_result(h2_a["href"], h2_a.text, snippet, found, limit):
                        break
        except Exception as e:
            logger.debug(f"Bing search error for '{query}': {e}")
        return found

    def search_duckduckgo(self, query: str, limit: int = 15) -> List[str]:
        """Searches DuckDuckGo Lite for real LinkedIn profile URLs."""
        found: List[str] = []
        try:
            resp = self.session.post(
                "https://lite.duckduckgo.com/lite/",
                data={"q": query},
                headers=self._get_headers(),
                timeout=10.0,
            )
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                links = soup.find_all("a", class_="result-link")
                snippets = soup.find_all("td", class_="result-snippet")
                for link, snip in zip(links, snippets):
                    if self._record_result(link.get("href", ""), link.text, snip.text, found, limit):
                        break
        except Exception as e:
            logger.debug(f"DDG Lite error: {e}")
        return found

    def discover_leads(self, target: SearchTarget) -> List[str]:
        """
        Discovers real LinkedIn URLs using multi-engine search (Yahoo, Bing, DuckDuckGo).
        NEVER generates fake URLs.
        """
        if target.direct_urls:
            return target.direct_urls[:target.limit]

        query = target.to_xray_query()
        if not query:
            return []

        logger.info(f"Executing search: {query}")
        results: List[str] = []

        for engine_fn in (self.search_yahoo, self.search_bing, self.search_duckduckgo):
            if len(results) >= target.limit:
                break
            for u in engine_fn(query, limit=target.limit - len(results)):
                if u not in results:
                    results.append(u)

        time.sleep(random.uniform(self.min_delay, self.max_delay))
        return results
