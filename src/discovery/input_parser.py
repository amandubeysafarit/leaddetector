"""Parser for input files: queries.txt and targets.json."""
import json
import re
from pathlib import Path
from typing import List, Dict, Any, Union
from .url_utils import is_linkedin_profile_url, normalize_linkedin_url

class SearchTarget:
    def __init__(self, raw_query: str = "", role: str = "", keywords: List[str] = None, 
                 location: str = "", company: str = "", limit: int = 20, direct_urls: List[str] = None):
        self.raw_query = raw_query
        self.role = role
        self.keywords = keywords or []
        self.location = location
        self.company = company
        self.limit = limit
        self.direct_urls = [normalize_linkedin_url(u) for u in (direct_urls or []) if is_linkedin_profile_url(u)]

    def to_xray_query(self) -> str:
        """Constructs an effective Google/DDG X-Ray search query for personal profiles."""
        if self.raw_query:
            if is_linkedin_profile_url(self.raw_query):
                return ""
            
            # Clean hiring phrases if searching for personal profiles
            cleaned = self.raw_query
            for phrase in ["looking for", "need a", "need", "hiring", "wanted", "we are hiring"]:
                cleaned = re.sub(r"(?i)\b" + re.escape(phrase) + r"\b", "", cleaned).strip()
            
            if cleaned:
                return f'site:linkedin.com/in/ "{cleaned}"'
            return f'site:linkedin.com/in/ {self.raw_query}'

        parts = ['site:linkedin.com/in/']
        if self.role:
            parts.append(f'"{self.role}"')
        if self.company:
            parts.append(f'"{self.company}"')
        if self.location:
            parts.append(f'"{self.location}"')
        if self.keywords:
            kw_str = " OR ".join([f'"{k}"' for k in self.keywords])
            parts.append(f'({kw_str})')
        return " ".join(parts)

class InputParser:
    @staticmethod
    def parse_queries_file(file_path: Union[str, Path], default_limit: int = 20) -> List[SearchTarget]:
        path = Path(file_path)
        if not path.exists():
            return []

        targets: List[SearchTarget] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if is_linkedin_profile_url(line):
                    targets.append(SearchTarget(direct_urls=[line], limit=1))
                else:
                    targets.append(SearchTarget(raw_query=line, limit=default_limit))
        return targets

    @staticmethod
    def parse_targets_json(file_path: Union[str, Path], default_limit: int = 20) -> List[SearchTarget]:
        path = Path(file_path)
        if not path.exists():
            return []

        targets: List[SearchTarget] = []
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                for item in data:
                    profile_urls = item.get("profile_urls", [])
                    if profile_urls:
                        targets.append(SearchTarget(
                            direct_urls=profile_urls,
                            limit=len(profile_urls)
                        ))
                    else:
                        targets.append(SearchTarget(
                            role=item.get("role", ""),
                            keywords=item.get("keywords", []),
                            location=item.get("location", ""),
                            company=item.get("company", ""),
                            limit=item.get("limit", default_limit)
                        ))
        return targets
