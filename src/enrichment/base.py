"""Abstract base class for third-party contact enrichment providers."""
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from pydantic import BaseModel

class ContactResult(BaseModel):
    email: Optional[str] = None
    email_status: str = "NOT_FOUND"  # VERIFIED, RISKY, NOT_FOUND
    phone: Optional[str] = None
    confidence_score: float = 0.0
    provider_name: str = "generic"

class BaseEnrichmentProvider(ABC):
    @abstractmethod
    def enrich_lead(self, first_name: str, last_name: str, company: str, linkedin_url: str) -> ContactResult:
        """Find contact details (email/phone) for a lead."""
        pass
