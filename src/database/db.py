"""SQLite database connection and schema management."""
import sqlite3
import os
from pathlib import Path
from typing import Optional

DEFAULT_DB_PATH = Path("data/leads.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    linkedin_url TEXT UNIQUE NOT NULL,
    profile_id TEXT UNIQUE,
    full_name TEXT,
    first_name TEXT,
    last_name TEXT,
    headline TEXT,
    designation TEXT,
    company TEXT,
    location TEXT,
    industry TEXT,
    intent_category TEXT DEFAULT 'UNKNOWN',
    intent_score INTEGER DEFAULT 0,
    scoring_reasons TEXT,
    email TEXT,
    email_status TEXT,
    phone TEXT,
    status TEXT DEFAULT 'DISCOVERED',
    source_query TEXT,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_leads_url ON leads(linkedin_url);
CREATE INDEX IF NOT EXISTS idx_leads_profile_id ON leads(profile_id);
CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_intent ON leads(intent_category);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    finished_at TIMESTAMP,
    source_info TEXT,
    total_discovered INTEGER DEFAULT 0,
    duplicates_skipped INTEGER DEFAULT 0,
    scraped_count INTEGER DEFAULT 0,
    scored_count INTEGER DEFAULT 0,
    high_intent_count INTEGER DEFAULT 0,
    medium_intent_count INTEGER DEFAULT 0,
    low_intent_count INTEGER DEFAULT 0,
    enriched_count INTEGER DEFAULT 0,
    failed_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'IN_PROGRESS'
);

CREATE TABLE IF NOT EXISTS search_queries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    query_text TEXT UNIQUE NOT NULL,
    last_searched_at TIMESTAMP,
    results_found INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS post_leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_url TEXT UNIQUE NOT NULL,
    profile_url TEXT,
    author_name TEXT,
    author_headline TEXT,
    company_name TEXT,
    post_text TEXT,
    requirement_summary TEXT,
    role_or_need_type TEXT,
    person_name TEXT,
    email_if_present TEXT,
    phone_if_present TEXT,
    intent_level TEXT DEFAULT 'Low',
    intent_reason TEXT,
    status TEXT DEFAULT 'RAW',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_post_leads_url ON post_leads(post_url);
CREATE INDEX IF NOT EXISTS idx_post_leads_intent ON post_leads(intent_level);
CREATE INDEX IF NOT EXISTS idx_post_leads_status ON post_leads(status);

"""

class Database:
    def __init__(self, db_path: Optional[str | Path] = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def init_db(self):
        with self.get_connection() as conn:
            conn.executescript(SCHEMA_SQL)
            conn.commit()
