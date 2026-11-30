"""Repository class for CRUD and state operations on leads and runs."""
import sqlite3
import json
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any, Tuple
from .db import Database
from .models import LeadModel, PostLeadModel, LeadStatus, IntentCategory

def get_utc_iso():
    return datetime.now(timezone.utc).isoformat()

class LeadRepository:
    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()

    def is_duplicate_url(self, linkedin_url: str) -> bool:
        """Check if a LinkedIn URL already exists in the database."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM leads WHERE linkedin_url = ? LIMIT 1", (linkedin_url,))
            return cursor.fetchone() is not None

    def is_duplicate_profile_id(self, profile_id: str) -> bool:
        """Check if a unique profile ID/handle already exists."""
        if not profile_id:
            return False
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM leads WHERE profile_id = ? LIMIT 1", (profile_id,))
            return cursor.fetchone() is not None

    def insert_discovered_lead(self, linkedin_url: str, profile_id: Optional[str] = None, source_query: Optional[str] = None) -> Optional[int]:
        """Insert newly discovered lead if not duplicate. Returns lead id or None."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            try:
                cursor.execute(
                    """
                    INSERT INTO leads (linkedin_url, profile_id, status, source_query, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (linkedin_url, profile_id, LeadStatus.DISCOVERED.value, source_query, now, now)
                )
                conn.commit()
                return cursor.lastrowid
            except sqlite3.IntegrityError:
                return None

    def upsert_scraped_lead(self, lead: LeadModel) -> int:
        """Update or insert full lead details after collection & scoring."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            cursor.execute(
                """
                INSERT INTO leads (
                    linkedin_url, profile_id, full_name, first_name, last_name,
                    headline, designation, company, location, industry,
                    intent_category, intent_score, scoring_reasons,
                    email, email_status, phone, status, source_query,
                    error_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(linkedin_url) DO UPDATE SET
                    profile_id=coalesce(excluded.profile_id, leads.profile_id),
                    full_name=coalesce(excluded.full_name, leads.full_name),
                    first_name=coalesce(excluded.first_name, leads.first_name),
                    last_name=coalesce(excluded.last_name, leads.last_name),
                    headline=coalesce(excluded.headline, leads.headline),
                    designation=coalesce(excluded.designation, leads.designation),
                    company=coalesce(excluded.company, leads.company),
                    location=coalesce(excluded.location, leads.location),
                    industry=coalesce(excluded.industry, leads.industry),
                    intent_category=excluded.intent_category,
                    intent_score=excluded.intent_score,
                    scoring_reasons=excluded.scoring_reasons,
                    email=coalesce(excluded.email, leads.email),
                    email_status=coalesce(excluded.email_status, leads.email_status),
                    phone=coalesce(excluded.phone, leads.phone),
                    status=excluded.status,
                    error_message=excluded.error_message,
                    updated_at=excluded.updated_at
                """,
                (
                    lead.linkedin_url, lead.profile_id, lead.full_name, lead.first_name, lead.last_name,
                    lead.headline, lead.designation, lead.company, lead.location, lead.industry,
                    lead.intent_category, lead.intent_score, lead.scoring_reasons,
                    lead.email, lead.email_status, lead.phone, lead.status, lead.source_query,
                    lead.error_message, now, now
                )
            )
            conn.commit()
            return cursor.lastrowid

    def get_pending_leads(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Get leads that are discovered or failed, ready for resume/collection."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM leads 
                WHERE status IN ('DISCOVERED', 'FAILED')
                ORDER BY id ASC LIMIT ?
                """,
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_leads_for_export(self, intent: Optional[str] = None, date_str: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve leads with optional filters for intent or date."""
        query = "SELECT * FROM leads WHERE 1=1"
        params = []
        if intent:
            query += " AND intent_category = ?"
            params.append(intent.upper())
        if date_str:
            query += " AND DATE(created_at) = DATE(?)"
            params.append(date_str)
        query += " ORDER BY intent_score DESC, id DESC"

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    def get_high_intent_leads_for_enrichment(self, limit: int = 25) -> List[Dict[str, Any]]:
        """Retrieve high intent leads needing email/phone enrichment."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM leads 
                WHERE intent_category = 'HIGH' AND (email IS NULL OR email = '')
                ORDER BY intent_score DESC LIMIT ?
                """,
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def update_lead_enrichment(self, lead_id: int, email: str, email_status: str, phone: Optional[str] = None):
        """Update contact enrichment details for a lead."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            cursor.execute(
                """
                UPDATE leads
                SET email = ?, email_status = ?, phone = ?, status = 'ENRICHED', updated_at = ?
                WHERE id = ?
                """,
                (email, email_status, phone, now, lead_id)
            )
            conn.commit()

    def record_run_start(self, run_id: str, source_info: str) -> None:
        """Create a new execution run record."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            cursor.execute(
                """
                INSERT INTO runs (run_id, started_at, source_info, status)
                VALUES (?, ?, ?, 'IN_PROGRESS')
                """,
                (run_id, now, source_info)
            )
            conn.commit()

    def record_run_finish(self, run_id: str, stats: Dict[str, Any], status: str = "COMPLETED") -> None:
        """Finalize run record with execution metrics."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            cursor.execute(
                """
                UPDATE runs SET
                    finished_at = ?,
                    total_discovered = ?,
                    duplicates_skipped = ?,
                    scraped_count = ?,
                    scored_count = ?,
                    high_intent_count = ?,
                    medium_intent_count = ?,
                    low_intent_count = ?,
                    enriched_count = ?,
                    failed_count = ?,
                    status = ?
                WHERE run_id = ?
                """,
                (
                    now,
                    stats.get("total_discovered", 0),
                    stats.get("duplicates_skipped", 0),
                    stats.get("scraped_count", 0),
                    stats.get("scored_count", 0),
                    stats.get("high_intent_count", 0),
                    stats.get("medium_intent_count", 0),
                    stats.get("low_intent_count", 0),
                    stats.get("enriched_count", 0),
                    stats.get("failed_count", 0),
                    status,
                    run_id
                )
            )
            conn.commit()

    def get_overall_stats(self) -> Dict[str, Any]:
        """Aggregate total leads stats from database."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM leads")
            total = cursor.fetchone()[0]

            cursor.execute("SELECT intent_category, COUNT(*) FROM leads GROUP BY intent_category")
            intent_counts = {row[0]: row[1] for row in cursor.fetchall()}

            cursor.execute("SELECT status, COUNT(*) FROM leads GROUP BY status")
            status_counts = {row[0]: row[1] for row in cursor.fetchall()}

            cursor.execute("SELECT COUNT(*) FROM leads WHERE email IS NOT NULL AND email != ''")
            enriched = cursor.fetchone()[0]

            # Post leads stats
            cursor.execute("SELECT COUNT(*) FROM post_leads")
            total_posts = cursor.fetchone()[0]
            cursor.execute("SELECT intent_level, COUNT(*) FROM post_leads GROUP BY intent_level")
            post_intents = {row[0]: row[1] for row in cursor.fetchall()}

            return {
                "total_leads": total,
                "high_intent": intent_counts.get("HIGH", 0),
                "medium_intent": intent_counts.get("MEDIUM", 0),
                "low_intent": intent_counts.get("LOW", 0),
                "unknown_intent": intent_counts.get("UNKNOWN", 0),
                "status_breakdown": status_counts,
                "enriched_contacts": enriched,
                "total_post_leads": total_posts,
                "post_intent_breakdown": post_intents
            }

    # ------------------ Post Leads Methods ------------------

    def is_duplicate_post(self, post_url: str) -> bool:
        """Check if post URL already exists."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT 1 FROM post_leads WHERE post_url = ? LIMIT 1", (post_url,))
            return cursor.fetchone() is not None

    def upsert_extracted_post(self, post: PostLeadModel) -> int:
        """Insert or update an AI-extracted post lead."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            now = get_utc_iso()
            cursor.execute(
                """
                INSERT INTO post_leads (
                    post_url, profile_url, author_name, author_headline, company_name,
                    post_text, requirement_summary, role_or_need_type, person_name,
                    email_if_present, phone_if_present, intent_level, intent_reason,
                    status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(post_url) DO UPDATE SET
                    profile_url=coalesce(excluded.profile_url, post_leads.profile_url),
                    author_name=coalesce(excluded.author_name, post_leads.author_name),
                    author_headline=coalesce(excluded.author_headline, post_leads.author_headline),
                    company_name=coalesce(excluded.company_name, post_leads.company_name),
                    post_text=excluded.post_text,
                    requirement_summary=excluded.requirement_summary,
                    role_or_need_type=excluded.role_or_need_type,
                    person_name=excluded.person_name,
                    email_if_present=excluded.email_if_present,
                    phone_if_present=excluded.phone_if_present,
                    intent_level=excluded.intent_level,
                    intent_reason=excluded.intent_reason,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (
                    post.post_url, post.profile_url, post.author_name, post.author_headline,
                    post.company_name, post.post_text, post.requirement_summary,
                    post.role_or_need_type, post.person_name, post.email_if_present,
                    post.phone_if_present, post.intent_level, post.intent_reason,
                    post.status, now, now
                )
            )
            conn.commit()
            return cursor.lastrowid

    def get_post_leads_for_export(self, intent_level: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve post leads with optional intent filter."""
        query = "SELECT * FROM post_leads WHERE 1=1"
        params = []
        if intent_level:
            query += " AND LOWER(intent_level) = LOWER(?)"
            params.append(intent_level)
        query += " ORDER BY id DESC"

        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    def clear_all_data(self) -> Dict[str, int]:
        """Clear all records from leads, post_leads, search_queries, and runs tables."""
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM leads")
            leads_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM post_leads")
            posts_count = cursor.fetchone()[0]

            cursor.execute("DELETE FROM leads")
            cursor.execute("DELETE FROM post_leads")
            cursor.execute("DELETE FROM search_queries")
            cursor.execute("DELETE FROM runs")
            conn.commit()
            return {"leads": leads_count, "posts": posts_count}


