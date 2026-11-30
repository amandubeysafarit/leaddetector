"""Pattern-based mock enrichment provider for high-intent testing without paid API keys."""
import re
from typing import Optional
from .base import BaseEnrichmentProvider, ContactResult
from .email_verifier import EmailVerifier

class MockEnrichmentProvider(BaseEnrichmentProvider):
    def __init__(self, domain_fallback: str = "example.com"):
        self.domain_fallback = domain_fallback

    def _sanitize_company_domain(self, company: Optional[str]) -> str:
        if not company:
            return self.domain_fallback
        clean = re.sub(r"[^a-zA-Z0-9]", "", company).lower()
        return f"{clean}.com" if clean else self.domain_fallback

    def enrich_lead(self, first_name: str, last_name: str, company: str, linkedin_url: str) -> ContactResult:
        if not first_name:
            return ContactResult(provider_name="mock", email_status="NOT_FOUND")

        clean_first = re.sub(r"[^a-zA-Z]", "", first_name).lower()
        clean_last = re.sub(r"[^a-zA-Z]", "", last_name).lower() if last_name else ""
        domain = self._sanitize_company_domain(company)

        if clean_last:
            candidate_email = f"{clean_first}.{clean_last}@{domain}"
        else:
            candidate_email = f"{clean_first}@{domain}"

        is_valid, status = EmailVerifier.verify_domain_mx(candidate_email)
        
        return ContactResult(
            email=candidate_email,
            email_status="VERIFIED" if is_valid else "RISKY",
            phone="+91-98" + "".join([str(abs(hash(candidate_email)) % 10) for _ in range(8)]),
            confidence_score=0.85,
            provider_name="pattern_matcher"
        )
