"""Core Orchestrator Pipeline coordinating Discovery, Collection, Scoring, Enrichment, and Export."""
import uuid
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List

from .database.db import Database
from .database.models import LeadModel, LeadStatus, IntentCategory
from .database.repository import LeadRepository
from .discovery.input_parser import InputParser, SearchTarget
from .discovery.xray_searcher import XRaySearcher
from .discovery.url_utils import normalize_linkedin_url, extract_profile_id
from .collector.profile_parser import ProfileCollector
from .processing.cleaner import DataCleaner
from .processing.scorer import LeadScorer
from .enrichment.mock_provider import MockEnrichmentProvider
from .exporter.file_export import LeadExporter
from .exporter.reporter import ExecutionReporter
from .ai_extractor.extractor import AIExtractionEngine
from .collector.post_collector import PostCollector

logger = logging.getLogger(__name__)

class LeadPipeline:
    def __init__(self, db_path: Optional[str] = "data/leads.db"):
        self.db = Database(db_path)
        self.repo = LeadRepository(self.db)
        self.searcher = XRaySearcher()
        self.collector = ProfileCollector()
        self.scorer = LeadScorer()
        self.enricher = MockEnrichmentProvider()
        self.exporter = LeadExporter()
        self.reporter = ExecutionReporter()
        self.ai_extractor = AIExtractionEngine()
        self.post_collector = PostCollector()

    def run_from_targets(
        self,
        targets: List[SearchTarget],
        limit: int = 50,
        enrich_high_intent: bool = True,
        source_label: str = "targets"
    ) -> Dict[str, Any]:
        """Runs end-to-end pipeline on a list of SearchTarget objects."""
        run_id = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"
        self.repo.record_run_start(run_id, source_label)

        stats = {
            "source_info": source_label,
            "total_discovered": 0,
            "duplicates_skipped": 0,
            "scraped_count": 0,
            "scored_count": 0,
            "high_intent_count": 0,
            "medium_intent_count": 0,
            "low_intent_count": 0,
            "enriched_count": 0,
            "failed_count": 0
        }

        print(f"\n[🚀] Starting Lead Generation Run: {run_id}")
        print(f"[📋] Source: {source_label} | Processing Limit: {limit} leads\n")

        # Step 1: Discovery & Duplicate Check
        discovered_urls_map = {} # url -> source_query
        for target in targets:
            urls = self.searcher.discover_leads(target)
            for url in urls:
                clean_url = normalize_linkedin_url(url)
                if not clean_url:
                    continue
                
                stats["total_discovered"] += 1
                # Duplicate Check in SQLite
                if self.repo.is_duplicate_url(clean_url):
                    stats["duplicates_skipped"] += 1
                    logger.info(f"Skipping duplicate: {clean_url}")
                else:
                    discovered_urls_map[clean_url] = target.raw_query or target.role or "direct_target"
                    self.repo.insert_discovered_lead(
                        clean_url,
                        profile_id=extract_profile_id(clean_url),
                        source_query=discovered_urls_map[clean_url]
                    )

        new_urls = list(discovered_urls_map.keys())[:limit]
        print(f"[🔍] Discovery Complete: {stats['total_discovered']} URLs discovered, "
              f"{stats['duplicates_skipped']} duplicates skipped, {len(new_urls)} new profiles queued.")

        # Step 2: Collection, Cleaning & Scoring
        for idx, url in enumerate(new_urls, 1):
            source_q = discovered_urls_map.get(url, "")
            print(f"  [{idx}/{len(new_urls)}] Processing: {url}")
            try:
                lead = self.collector.fetch_profile_data(url, source_query=source_q)
                
                # Scoring
                category, score, reasons = self.scorer.score_lead(
                    designation=lead.designation or "",
                    company=lead.company or "",
                    location=lead.location or "",
                    headline=lead.headline or ""
                )
                lead.intent_category = category
                lead.intent_score = score
                lead.scoring_reasons = reasons
                lead.status = LeadStatus.SCORED

                # Save Scored Lead
                self.repo.upsert_scraped_lead(lead)
                stats["scraped_count"] += 1
                stats["scored_count"] += 1

                if category == IntentCategory.HIGH:
                    stats["high_intent_count"] += 1
                    print(f"      ⭐ [HIGH INTENT: Score {score}] {lead.full_name or 'N/A'} - {lead.designation or 'N/A'}")
                elif category == IntentCategory.MEDIUM:
                    stats["medium_intent_count"] += 1
                    print(f"      🔹 [MEDIUM INTENT: Score {score}] {lead.full_name or 'N/A'} - {lead.designation or 'N/A'}")
                else:
                    stats["low_intent_count"] += 1
                    print(f"      ⚪ [LOW INTENT: Score {score}] {lead.full_name or 'N/A'}")

            except Exception as e:
                stats["failed_count"] += 1
                logger.error(f"Failed processing {url}: {e}")

        # Step 3: Contact Enrichment for High Intent Leads
        if enrich_high_intent and stats["high_intent_count"] > 0:
            print(f"\n[📧] Contact Enrichment for High-Intent Leads...")
            leads_to_enrich = self.repo.get_high_intent_leads_for_enrichment(limit=limit)
            for l_data in leads_to_enrich:
                lead_id = l_data["id"]
                contact = self.enricher.enrich_lead(
                    first_name=l_data.get("first_name", ""),
                    last_name=l_data.get("last_name", ""),
                    company=l_data.get("company", ""),
                    linkedin_url=l_data.get("linkedin_url", "")
                )
                if contact.email:
                    self.repo.update_lead_enrichment(
                        lead_id=lead_id,
                        email=contact.email,
                        email_status=contact.email_status,
                        phone=contact.phone
                    )
                    stats["enriched_count"] += 1
                    print(f"      ✓ Enriched: {l_data.get('full_name')} -> {contact.email} ({contact.email_status})")

        # Step 4: Final Database Status Update & Run Record
        self.repo.record_run_finish(run_id, stats, status="COMPLETED")

        # Step 5: Update Master CSV
        all_leads = self.repo.get_leads_for_export()
        master_path = self.exporter.update_master_csv(all_leads, lead_type="Profile")
        report_text = self.reporter.generate_report(run_id, stats)

        print("\n" + report_text)
        print(f"\n[💾 Master File] Leads saved and updated in: {master_path}")

        return stats

    def resume_pending(self, limit: int = 50, enrich_high_intent: bool = True) -> Dict[str, Any]:
        """Resumes pending leads from database that were discovered but not yet scraped/scored."""
        pending = self.repo.get_pending_leads(limit=limit)
        if not pending:
            print("[✓] No pending leads found in database to resume.")
            return {"status": "NO_PENDING_WORK"}

        print(f"[🔄] Resuming {len(pending)} pending leads from database...")
        targets = []
        for p in pending:
            targets.append(SearchTarget(direct_urls=[p["linkedin_url"]], limit=1))

        return self.run_from_targets(targets, limit=limit, enrich_high_intent=enrich_high_intent, source_label="resume_queue")

    def process_posts(
        self,
        raw_posts: List[Dict[str, Any]],
        high_intent_only: bool = False
    ) -> Dict[str, Any]:
        """
        Runs AI Extraction & Filtering on LinkedIn posts to discover hiring / client needs.
        Saves results in database and exports date-wise CSV and JSON.
        """
        print(f"\n[🤖] Starting AI Post Extraction & Filtering Pipeline ({len(raw_posts)} posts queued)")
        stats = {
            "total_posts": len(raw_posts),
            "duplicates_skipped": 0,
            "processed": 0,
            "high_intent": 0,
            "medium_intent": 0,
            "low_intent": 0
        }

        for idx, post in enumerate(raw_posts, 1):
            url = post.get("post_url", f"urn:post:{idx}")
            if self.repo.is_duplicate_post(url):
                stats["duplicates_skipped"] += 1
                print(f"  [{idx}/{len(raw_posts)}] ⏩ Skipping duplicate post: {url}")
                continue

            extracted = self.ai_extractor.extract_and_filter(post)
            self.repo.upsert_extracted_post(extracted)
            stats["processed"] += 1

            intent = extracted.intent_level
            if intent == "High":
                stats["high_intent"] += 1
                icon = "🔥 [HIGH INTENT]"
            elif intent == "Medium":
                stats["medium_intent"] += 1
                icon = "🔹 [MEDIUM INTENT]"
            else:
                stats["low_intent"] += 1
                icon = "⚪ [LOW INTENT]"

            print(f"  [{idx}/{len(raw_posts)}] {icon} {extracted.person_name} ({extracted.company_name or 'N/A'})")
            print(f"      📌 Need / Role : {extracted.role_or_need_type}")
            print(f"      📝 Summary     : {extracted.requirement_summary}")
            if extracted.email_if_present:
                print(f"      📧 Email       : {extracted.email_if_present}")
            if extracted.phone_if_present:
                print(f"      📞 Phone       : {extracted.phone_if_present}")

        # Update Master CSV
        all_posts = self.repo.get_post_leads_for_export(intent_level="High" if high_intent_only else None)
        master_path = self.exporter.update_master_csv(all_posts, lead_type="Post")

        print("\n==================================================================")
        print("          AI POST EXTRACTION & FILTERING REPORT                  ")
        print("==================================================================")
        print(f" Total Posts Analyzed    : {stats['total_posts']}")
        print(f" Duplicates Skipped      : {stats['duplicates_skipped']}")
        print(f" New Leads Extracted     : {stats['processed']}")
        print(f" 🔥 High Intent Leads    : {stats['high_intent']} (Queued for Outreach)")
        print(f" 🔹 Medium Intent Leads  : {stats['medium_intent']}")
        print(f" ⚪ Low Intent Leads     : {stats['low_intent']}")
        print("==================================================================")
        print(f"[💾 Master File] Leads saved and updated in: {master_path}")

        return stats

