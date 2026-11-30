"""Data models and enums for LinkedIn Lead Generation System."""
from enum import Enum
from typing import Optional, Dict, Any
from datetime import datetime, timezone
from pydantic import BaseModel, Field

def utc_now():
    return datetime.now(timezone.utc)

class LeadStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    SCRAPED = "SCRAPED"
    CLEANED = "CLEANED"
    SCORED = "SCORED"
    ENRICHED = "ENRICHED"
    FAILED = "FAILED"

class IntentCategory(str, Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    UNKNOWN = "UNKNOWN"

class LeadModel(BaseModel):
    id: Optional[int] = None
    linkedin_url: str
    profile_id: Optional[str] = None
    full_name: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    headline: Optional[str] = None
    designation: Optional[str] = None
    company: Optional[str] = None
    location: Optional[str] = None
    industry: Optional[str] = None
    intent_category: IntentCategory = IntentCategory.UNKNOWN
    intent_score: int = 0
    scoring_reasons: Optional[str] = None
    email: Optional[str] = None
    email_status: Optional[str] = None
    phone: Optional[str] = None
    status: LeadStatus = LeadStatus.DISCOVERED
    source_query: Optional[str] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = Field(default_factory=utc_now)
    updated_at: Optional[datetime] = Field(default_factory=utc_now)

    class Config:
        use_enum_values = True

class PostLeadModel(BaseModel):
    id: Optional[int] = None
    post_url: str
    profile_url: Optional[str] = None
    author_name: Optional[str] = None
    author_headline: Optional[str] = None
    company_name: Optional[str] = None
    post_text: str
    requirement_summary: Optional[str] = None
    role_or_need_type: Optional[str] = None
    person_name: Optional[str] = None
    email_if_present: Optional[str] = None
    phone_if_present: Optional[str] = None
    intent_level: str = "Low"  # High, Medium, Low
    intent_reason: Optional[str] = None
    status: str = "RAW"  # RAW, EXTRACTED, OUTREACH_READY
    created_at: Optional[datetime] = Field(default_factory=utc_now)
    updated_at: Optional[datetime] = Field(default_factory=utc_now)

    class Config:
        use_enum_values = True
