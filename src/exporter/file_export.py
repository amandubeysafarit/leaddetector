"""Single Master CSV Exporter for LinkedIn Leads.
Consolidates all leads (Profile & Posts) into ONE single 'exports/leads.csv' file.
Appends and updates new entries without creating duplicate files or date folders.
"""
import time
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
import pandas as pd

logger = logging.getLogger(__name__)

MASTER_COLUMNS = [
    "name",
    "company",
    "role_or_need",
    "requirement_summary",
    "intent_level",
    "email",
    "phone",
    "url",
    "type",
    "date_added"
]

class LeadExporter:
    def __init__(self, base_export_dir: str = "exports", master_file_name: str = "leads.csv"):
        self.base_dir = Path(base_export_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.master_csv_path = self.base_dir / master_file_name

    def _safe_write_csv(self, df: pd.DataFrame, max_retries: int = 5, retry_delay: float = 2.0) -> bool:
        """
        Writes dataframe to exports/leads.csv.
        If locked by Excel, prompts the user to close it and retries without creating multiple files.
        """
        for attempt in range(1, max_retries + 1):
            try:
                df.to_csv(self.master_csv_path, index=False, encoding="utf-8-sig")
                return True
            except PermissionError:
                print(f"\n[⚠️ File Locked - Attempt {attempt}/{max_retries}]")
                print(f"   '{self.master_csv_path}' file Excel ya kisi program mein open hai.")
                print(f"   Kripya file ko close karein taaki naye leads update ho sakein...")
                if attempt < max_retries:
                    time.sleep(retry_delay)
                else:
                    print(f"[❌ Error] File close nahi hui. Naye leads save nahi ho sake.")
                    return False
            except Exception as e:
                logger.error(f"Error writing to {self.master_csv_path}: {e}")
                return False
        return False

    def update_master_csv(self, raw_leads: List[Dict[str, Any]], lead_type: str = "Lead") -> str:
        """
        Updates the SINGLE master CSV file (exports/leads.csv).
        Loads existing leads, merges new leads by URL, and saves back to the same file.
        No date folders, no extra CSVs, no JSON files.
        """
        if not raw_leads:
            return str(self.master_csv_path)

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        normalized_rows = []

        for item in raw_leads:
            # Determine if this is a Post lead or a Profile lead
            if "role_or_need_type" in item or "post_url" in item:
                # Post lead
                name = item.get("person_name") or item.get("author_name") or "Unknown"
                company = item.get("company_name") or "N/A"
                role = item.get("role_or_need_type") or "Client Need"
                summary = item.get("requirement_summary") or item.get("post_text") or ""
                intent = item.get("intent_level") or "Medium"
                email = item.get("email_if_present") or ""
                phone = item.get("phone_if_present") or ""
                url = item.get("post_url") or item.get("profile_url") or ""
                l_type = "Post Hiring/Need"
            else:
                # Profile lead
                name = item.get("full_name") or item.get("name") or "Unknown"
                company = item.get("company") or "N/A"
                role = item.get("designation") or "Professional"
                summary = item.get("headline") or item.get("scoring_reasons") or ""
                intent = item.get("intent_category") or "Medium"
                email = item.get("email") or ""
                phone = item.get("phone") or ""
                url = item.get("linkedin_url") or ""
                l_type = "Profile Lead"

            normalized_rows.append({
                "name": name,
                "company": company,
                "role_or_need": role,
                "requirement_summary": summary,
                "intent_level": intent,
                "email": email,
                "phone": phone,
                "url": url,
                "type": l_type,
                "date_added": item.get("created_at") or now_str
            })

        new_df = pd.DataFrame(normalized_rows)

        # Merge with existing master CSV if exists
        if self.master_csv_path.exists():
            try:
                existing_df = pd.read_csv(self.master_csv_path)
                combined_df = pd.concat([existing_df, new_df], ignore_index=True)
                # Deduplicate by URL, keeping the latest row
                if "url" in combined_df.columns:
                    # Filter non-empty URLs for deduplication
                    has_url = combined_df["url"].notna() & (combined_df["url"] != "")
                    df_with_url = combined_df[has_url].drop_duplicates(subset=["url"], keep="last")
                    df_without_url = combined_df[~has_url]
                    combined_df = pd.concat([df_with_url, df_without_url], ignore_index=True)
            except Exception as e:
                logger.warning(f"Could not read existing {self.master_csv_path}: {e}")
                combined_df = new_df
        else:
            combined_df = new_df

        # Ensure all columns exist and order them
        for col in MASTER_COLUMNS:
            if col not in combined_df.columns:
                combined_df[col] = ""
        combined_df = combined_df[MASTER_COLUMNS]

        self._safe_write_csv(combined_df)
        print(f"\n[💾 Master CSV Updated] Total Leads in '{self.master_csv_path}': {len(combined_df)}")
        return str(self.master_csv_path)

    # Backward compatibility wrappers
    def export_leads(self, leads: List[Dict[str, Any]], target_date: Optional[str] = None) -> Dict[str, str]:
        path = self.update_master_csv(leads, lead_type="Profile")
        return {"all_csv": path, "master_csv": path}

    def export_post_leads(self, post_leads: List[Dict[str, Any]], target_date: Optional[str] = None) -> Dict[str, str]:
        path = self.update_master_csv(post_leads, lead_type="Post")
        return {"all_csv": path, "master_csv": path}
