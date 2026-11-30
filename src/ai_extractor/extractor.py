"""AI and Rule-based Extraction & Filtering Engine for LinkedIn Posts."""
import os
import re
import json
import logging
import warnings
from typing import Dict, Any, Optional

# Suppress deprecation warnings from legacy google.generativeai
warnings.filterwarnings("ignore", category=FutureWarning)

from ..database.models import PostLeadModel
from ..processing.cleaner import DataCleaner

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_REGEX = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,5}[-.\s]?\d{4}")

DEFAULT_RULES_PATH = os.path.join("config", "scoring_rules.json")

class AIExtractionEngine:
    def __init__(self, api_key: Optional[str] = None, rules_path: Optional[str] = None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        self.rules_path = rules_path or DEFAULT_RULES_PATH
        self.rules = self._load_rules()
        self.llm_available = False

        if self.api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self.model = genai.GenerativeModel("gemini-1.5-flash")
                self.llm_available = True
                logger.info("Gemini LLM model initialized for AI extraction.")
            except Exception as e:
                logger.warning(f"Could not initialize Gemini LLM: {e}. Using smart rule/NLP engine.")

    def _load_rules(self) -> Dict[str, Any]:
        """Loads business rules and keywords from external JSON config file."""
        if os.path.exists(self.rules_path):
            try:
                with open(self.rules_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Error loading {self.rules_path}: {e}")
        return {}

    def extract_and_filter(self, raw_post: Dict[str, Any]) -> PostLeadModel:
        """
        Runs AI extraction and filtering on a raw post record.
        Extracts:
        - requirement_summary
        - role_or_need_type
        - person_name, company_name
        - email_if_present, phone_if_present
        - intent_level (High / Medium / Low)
        """
        post_text = raw_post.get("post_text", "").strip()
        author_name = raw_post.get("author_name", "").strip()
        headline = raw_post.get("author_headline", "").strip()
        company = raw_post.get("company_name", "").strip()
        post_url = raw_post.get("post_url", "").strip()
        profile_url = raw_post.get("profile_url", "").strip()

        # Try LLM if available
        if self.llm_available:
            try:
                return self._extract_with_gemini(raw_post)
            except Exception as e:
                logger.warning(f"Gemini LLM extraction failed: {e}. Falling back to Rule/NLP engine.")

        # Fallback to Smart Rule/NLP Engine
        return self._extract_with_rules(raw_post)

    def _extract_with_gemini(self, raw_post: Dict[str, Any]) -> PostLeadModel:
        """Structured AI extraction via LLM."""
        prompt = f"""
You are an expert sales intelligence assistant. Analyze this LinkedIn post and extract lead details in JSON format:

Post Author: {raw_post.get('author_name', '')}
Author Headline: {raw_post.get('author_headline', '')}
Company: {raw_post.get('company_name', '')}
Post Text:
\"\"\"{raw_post.get('post_text', '')}\"\"\"

Return ONLY valid JSON matching this schema:
{{
  "requirement_summary": "1-2 sentence summary of what is needed, hiring role, or business requirement",
  "role_or_need_type": "Specific role being hired, or need type (e.g. 'Hiring: VP Engineering', 'Vendor: Dev Agency', 'Partnership')",
  "person_name": "Author or hiring manager name",
  "company_name": "Company name if mentioned or known",
  "email_if_present": "email or null",
  "phone_if_present": "phone or null",
  "intent_level": "High" | "Medium" | "Low",
  "intent_reason": "Explanation why this is High/Medium/Low"
}}
"""
        response = self.model.generate_content(prompt)
        content = response.text.strip()
        # Clean markdown fences
        if content.startswith("```json"):
            content = content[7:]
        if content.startswith("```"):
            content = content[3:]
        if content.endswith("```"):
            content = content[:-3]
        
        data = json.loads(content.strip())
        intent = data.get("intent_level", "Low").capitalize()
        if intent not in ["High", "Medium", "Low"]:
            intent = "Low"

        return PostLeadModel(
            post_url=raw_post.get("post_url", ""),
            profile_url=raw_post.get("profile_url"),
            author_name=raw_post.get("author_name"),
            author_headline=raw_post.get("author_headline"),
            company_name=data.get("company_name") or raw_post.get("company_name"),
            post_text=raw_post.get("post_text", ""),
            requirement_summary=data.get("requirement_summary"),
            role_or_need_type=data.get("role_or_need_type"),
            person_name=data.get("person_name") or raw_post.get("author_name"),
            email_if_present=data.get("email_if_present"),
            phone_if_present=data.get("phone_if_present"),
            intent_level=intent,
            intent_reason=data.get("intent_reason"),
            status="OUTREACH_READY" if intent == "High" else "EXTRACTED"
        )

    def _extract_with_rules(self, raw_post: Dict[str, Any]) -> PostLeadModel:
        """Smart Rule and NLP-based extraction when LLM is offline or no API key is set."""
        post_text = raw_post.get("post_text", "")
        author_name = raw_post.get("author_name", "")
        headline = raw_post.get("author_headline", "")
        company = raw_post.get("company_name", "")
        post_lower = post_text.lower()
        headline_lower = headline.lower()

        # 1. Email extraction
        email_match = EMAIL_REGEX.search(post_text)
        email = email_match.group(0) if email_match else None

        # 2. Phone extraction
        phone_match = PHONE_REGEX.search(post_text)
        phone = phone_match.group(0) if phone_match else None

        # 3. Person Name & Company
        person_name, _, _ = DataCleaner.clean_name(author_name) if author_name else ("", "", "")
        if not company and headline:
            _, comp = DataCleaner.clean_title_and_company(headline)
            company = comp

        # 4. Intent Scoring & Need Type Identification from external config
        high_intent_roles = self.rules.get("intent_keywords", {}).get("high", [])
        post_rules = self.rules.get("post_extraction_rules", {})
        hiring_triggers = post_rules.get("hiring_triggers", ["hiring", "looking for", "urgently need", "job opening"])
        vendor_triggers = post_rules.get("vendor_seeking_triggers", ["agency", "freelancer", "vendor", "recommendation"])
        service_categories = post_rules.get("service_categories", {})

        is_hiring = any(k in post_lower for k in hiring_triggers)
        matched_roles = [r for r in high_intent_roles if r in post_lower or r in headline_lower]

        role_or_need = "General Discussion / Update"
        intent_level = "Low"
        reasons = []

        # Check all configured service categories dynamically from scoring_rules.json
        matched_service = None
        for category_name, kws in service_categories.items():
            if any(k in post_lower for k in kws):
                matched_service = category_name
                break

        has_commercial_intent = any(h in post_lower for h in (hiring_triggers + vendor_triggers))

        if matched_service and has_commercial_intent:
            intent_level = "High"
            role_or_need = f"Client Need: {matched_service}"
            reasons.append(f"High commercial intent: Seeking {matched_service}")
        elif is_hiring:
            if matched_roles:
                intent_level = "High"
                role_or_need = f"Hiring: {matched_roles[0].title()}"
                reasons.append(f"Actively hiring tech/decision-maker: {matched_roles[0]}")
            else:
                intent_level = "Medium"
                role_or_need = "Hiring: General Role"
                reasons.append("Actively hiring / looking for candidates")
        elif any(v in post_lower for v in vendor_triggers):
            intent_level = "High"
            role_or_need = "Vendor / Service Needed"
            reasons.append("Looking for external agency / vendor")
        elif matched_roles and any(w in headline_lower for w in ["founder", "ceo", "director"]):
            intent_level = "Medium"
            role_or_need = f"Executive Post: {headline}"
            reasons.append("Post by executive/founder")
        else:
            intent_level = "Low"
            reasons.append("Informational or low buying/hiring intent")

        if email:
            reasons.append(f"Direct email provided ({email})")
            if intent_level != "Low":
                intent_level = "High"

        # 5. Requirement Summary Generation
        summary = self._generate_summary(post_text, is_hiring, role_or_need)

        return PostLeadModel(
            post_url=raw_post.get("post_url", ""),
            profile_url=raw_post.get("profile_url"),
            author_name=author_name,
            author_headline=headline,
            company_name=company,
            post_text=post_text,
            requirement_summary=summary,
            role_or_need_type=role_or_need,
            person_name=person_name or author_name,
            email_if_present=email,
            phone_if_present=phone,
            intent_level=intent_level,
            intent_reason="; ".join(reasons),
            status="OUTREACH_READY" if intent_level == "High" else "EXTRACTED"
        )

    def _generate_summary(self, text: str, is_hiring: bool, role: str) -> str:
        """Creates concise 1-2 sentence requirement summary."""
        sentences = [s.strip() for s in re.split(r"[.\n!]+", text) if len(s.strip()) > 15]
        for s in sentences:
            if any(k in s.lower() for k in ["hiring", "looking for", "need", "seeking", "join"]):
                return s[:200]
        if sentences:
            return sentences[0][:200]
        return f"{role} requirement mentioned in post."
