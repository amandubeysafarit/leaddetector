"""Safe LinkedIn lead discovery engine using search engines and public discovery."""
import time
import random
import logging
import re
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Any, Optional
from urllib.parse import quote_plus, unquote
from .url_utils import is_linkedin_profile_url, normalize_linkedin_url
from .input_parser import SearchTarget

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0"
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
            "DNT": "1"
        }

    def _extract_real_linkedin_url(self, href: str) -> Optional[str]:
        """Extracts and validates a real LinkedIn profile URL from search engine redirect links."""
        if not href:
            return None
        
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

    def search_yahoo(self, query: str, limit: int = 15) -> List[str]:
        """Searches Yahoo Search for real LinkedIn profile URLs."""
        found = []
        try:
            url = f"https://search.yahoo.com/search?p={quote_plus(query)}&n=20"
            resp = self.session.get(url, headers=self._get_headers(), timeout=10.0)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                # Search all links and result blocks
                results = soup.find_all("div", class_=re.compile(r"algo|Sr|compText")) or soup.find_all("li")
                for r in results:
                    a_tag = r.find("a", href=True)
                    if not a_tag:
                        continue
                    real_url = self._extract_real_linkedin_url(a_tag["href"])
                    if real_url and real_url not in found:
                        # Extract title and snippet
                        title = a_tag.text.strip()
                        snippet_tag = r.find("p") or r.find("span")
                        snippet = snippet_tag.text.strip() if snippet_tag else ""
                        self.snippet_cache[real_url] = {"title": title, "snippet": snippet}
                        found.append(real_url)
                        if len(found) >= limit:
                            break
        except Exception as e:
            logger.debug(f"Yahoo search error for '{query}': {e}")
        return found

    def search_bing(self, query: str, limit: int = 15) -> List[str]:
        """Searches Bing for real LinkedIn profile URLs."""
        found = []
        try:
            url = f"https://www.bing.com/search?q={quote_plus(query)}"
            resp = self.session.get(url, headers=self._get_headers(), timeout=10.0)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                items = soup.find_all("li", class_="b_algo")
                for item in items:
                    h2_a = item.find("h2").find("a", href=True) if item.find("h2") else None
                    if not h2_a:
                        continue
                    real_url = self._extract_real_linkedin_url(h2_a["href"])
                    if real_url and real_url not in found:
                        title = h2_a.text.strip()
                        p_tag = item.find("p")
                        snippet = p_tag.text.strip() if p_tag else ""
                        self.snippet_cache[real_url] = {"title": title, "snippet": snippet}
                        found.append(real_url)
                        if len(found) >= limit:
                            break
        except Exception as e:
            logger.debug(f"Bing search error for '{query}': {e}")
        return found

    def search_duckduckgo(self, query: str, limit: int = 15) -> List[str]:
        """Searches DuckDuckGo Lite for real LinkedIn profile URLs."""
        found = []
        try:
            resp = self.session.post(
                "https://lite.duckduckgo.com/lite/",
                data={"q": query},
                headers=self._get_headers(),
                timeout=10.0
            )
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, "html.parser")
                links = soup.find_all("a", class_="result-link")
                snippets = soup.find_all("td", class_="result-snippet")
                for link, snip in zip(links, snippets):
                    href = link.get("href", "")
                    real_url = self._extract_real_linkedin_url(href)
                    if real_url and real_url not in found:
                        title = link.text.strip()
                        snippet = snip.text.strip()
                        self.snippet_cache[real_url] = {"title": title, "snippet": snippet}
                        found.append(real_url)
                        if len(found) >= limit:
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
        results = []

        # 1. Try Yahoo Search
        results = self.search_yahoo(query, limit=target.limit)

        # 2. Try Bing Search if needed
        if len(results) < target.limit:
            bing_results = self.search_bing(query, limit=target.limit - len(results))
            for u in bing_results:
                if u not in results:
                    results.append(u)

        # 3. Try DuckDuckGo Lite if still needed
        if len(results) < target.limit:
            ddg_results = self.search_duckduckgo(query, limit=target.limit - len(results))
            for u in ddg_results:
                if u not in results:
                    results.append(u)

        time.sleep(random.uniform(self.min_delay, self.max_delay))
        return results
