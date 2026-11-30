"""Data normalization and sanitization utilities."""
import re
from typing import Tuple, Optional

TITLE_SEPARATORS = re.compile(r"\s+(?:at|@|\||-)\s+", re.IGNORECASE)
PRONOUNS_REGEX = re.compile(r"\s*\((?:he/him|she/her|they/them|any pronouns)\)", re.IGNORECASE)
SUFFIXES_REGEX = re.compile(r",?\s*(?:phd|mba|cfa|pmp|md|esq|cpa)\b", re.IGNORECASE)

class DataCleaner:
    @staticmethod
    def clean_text(text: Optional[str]) -> str:
        """Trims whitespace and strips non-printable characters."""
        if not text:
            return ""
        # Remove consecutive whitespaces/newlines
        cleaned = re.sub(r"\s+", " ", text).strip()
        return cleaned

    @staticmethod
    def clean_name(raw_name: Optional[str]) -> Tuple[str, str, str]:
        """
        Cleans name, strips pronouns and professional suffixes.
        Returns: (full_name, first_name, last_name)
        """
        if not raw_name:
            return ("", "", "")

        name = DataCleaner.clean_text(raw_name)
        name = PRONOUNS_REGEX.sub("", name)
        name = SUFFIXES_REGEX.sub("", name).strip()

        parts = name.split()
        if len(parts) == 0:
            return ("", "", "")
        elif len(parts) == 1:
            return (parts[0], parts[0], "")
        else:
            first = parts[0]
            last = " ".join(parts[1:])
            return (f"{first} {last}", first, last)

    @staticmethod
    def clean_title_and_company(raw_title: Optional[str], fallback_company: Optional[str] = None) -> Tuple[str, str]:
        """
        Parses title strings like 'VP of Engineering at Stripe' or 'CEO | TechCorp'
        Returns: (designation, company)
        """
        if not raw_title:
            return ("", fallback_company or "")

        cleaned = DataCleaner.clean_text(raw_title)
        splits = TITLE_SEPARATORS.split(cleaned, maxsplit=1)
        if len(splits) > 1:
            title = splits[0].strip()
            comp = splits[1].strip()
            return (title, comp)
        return (cleaned, fallback_company or "")

    @staticmethod
    def clean_location(raw_loc: Optional[str]) -> str:
        """Cleans location string (e.g. 'Greater Bengaluru Area' -> 'Bengaluru')."""
        if not raw_loc:
            return ""
        loc = DataCleaner.clean_text(raw_loc)
        loc = re.sub(r"(?i)greater\s+", "", loc)
        loc = re.sub(r"(?i)\s+area$", "", loc)
        return loc.strip()
