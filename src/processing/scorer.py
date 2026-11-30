"""Configurable Lead Intent Scoring Engine."""
import json
import logging
import re
from pathlib import Path
from typing import Dict, Any, Tuple, Optional, List
from ..database.models import IntentCategory

logger = logging.getLogger(__name__)

DEFAULT_RULES_PATH = Path("config/scoring_rules.json")

def contains_word_match(keyword: str, text: str) -> bool:
    """Checks if a keyword appears as a distinct word/phrase in text."""
    if not keyword or not text:
        return False
    # Use word boundary for single words, or exact phrase matching
    pattern = r"\b" + re.escape(keyword.lower()) + r"\b"
    return bool(re.search(pattern, text.lower()))

class LeadScorer:
    def __init__(self, rules_path: Optional[Path | str] = None):
        self.rules_path = Path(rules_path) if rules_path else DEFAULT_RULES_PATH
        self.rules = self._load_rules()

    def _load_rules(self) -> Dict[str, Any]:
        if self.rules_path.exists():
            try:
                with open(self.rules_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Failed to load scoring rules from {self.rules_path}: {e}")
        
        # Fallback default rules
        return {
            "weights": {"title_match": 45, "company_tier": 25, "location_match": 15, "completeness": 15},
            "thresholds": {"high_intent": 65, "medium_intent": 40},
            "intent_keywords": {
                "high": ["founder", "ceo", "cto", "vp", "vice president", "head of", "director"],
                "medium": ["lead", "manager", "team lead", "architect", "senior"],
                "low": ["intern", "student", "assistant", "associate"]
            },
            "target_industries_or_domains": ["saas", "software", "fintech", "ai", "b2b", "cloud"],
            "priority_locations": ["bangalore", "bengaluru", "mumbai", "delhi", "san francisco"]
        }

    def score_lead(self, designation: str, company: str, location: str, headline: str = "") -> Tuple[IntentCategory, int, str]:
        """
        Calculates intent score (0-100) and returns (IntentCategory, score, reasons_string).
        """
        score = 0
        reasons = []

        weights = self.rules.get("weights", {})
        thresholds = self.rules.get("thresholds", {})
        high_threshold = thresholds.get("high_intent", 65)
        med_threshold = thresholds.get("medium_intent", 40)

        title_lower = (designation or "").lower()
        headline_lower = (headline or "").lower()
        combined_title = f"{title_lower} {headline_lower}"
        company_lower = (company or "").lower()
        loc_lower = (location or "").lower()

        # 1. Job Role / Title Match
        high_kws = self.rules.get("intent_keywords", {}).get("high", [])
        med_kws = self.rules.get("intent_keywords", {}).get("medium", [])
        low_kws = self.rules.get("intent_keywords", {}).get("low", [])

        title_weight = weights.get("title_match", 45)
        matched_high = [k for k in high_kws if contains_word_match(k, combined_title)]
        matched_med = [k for k in med_kws if contains_word_match(k, combined_title)]
        matched_low = [k for k in low_kws if contains_word_match(k, combined_title)]

        if matched_high:
            score += title_weight
            reasons.append(f"+{title_weight} High Decision Maker ({', '.join(matched_high[:2])})")
        elif matched_med:
            pts = int(title_weight * 0.6)
            score += pts
            reasons.append(f"+{pts} Mid-level Title ({', '.join(matched_med[:2])})")
        elif matched_low:
            score -= 15
            reasons.append("-15 Low intent / junior role")
        else:
            pts = int(title_weight * 0.3)
            score += pts
            reasons.append(f"+{pts} General professional role")

        # 2. Industry / Company keywords match
        target_domains = self.rules.get("target_industries_or_domains", [])
        matched_domains = [d for d in target_domains if contains_word_match(d, headline_lower) or contains_word_match(d, company_lower)]
        domain_weight = weights.get("company_tier", 25)
        if matched_domains:
            score += domain_weight
            reasons.append(f"+{domain_weight} Target Industry/Domain ({', '.join(matched_domains[:2])})")
        elif company:
            pts = int(domain_weight * 0.5)
            score += pts
            reasons.append(f"+{pts} Has Company ({company})")

        # 3. Location Match
        priority_locs = self.rules.get("priority_locations", [])
        matched_locs = [l for l in priority_locs if contains_word_match(l, loc_lower)]
        loc_weight = weights.get("location_match", 15)
        if matched_locs:
            score += loc_weight
            reasons.append(f"+{loc_weight} Target Location ({matched_locs[0].title()})")
        elif location:
            pts = int(loc_weight * 0.5)
            score += pts
            reasons.append(f"+{pts} Location Known ({location})")

        # 4. Profile completeness
        comp_weight = weights.get("completeness", 15)
        completeness_score = 0
        if designation:
            completeness_score += 5
        if company:
            completeness_score += 5
        if location:
            completeness_score += 5
        score += completeness_score
        if completeness_score > 0:
            reasons.append(f"+{completeness_score} Profile Details Complete")

        # Clamp score between 0 and 100
        final_score = max(0, min(100, score))

        # Classify intent
        if final_score >= high_threshold:
            category = IntentCategory.HIGH
        elif final_score >= med_threshold:
            category = IntentCategory.MEDIUM
        else:
            category = IntentCategory.LOW

        reason_str = "; ".join(reasons)
        return category, final_score, reason_str
