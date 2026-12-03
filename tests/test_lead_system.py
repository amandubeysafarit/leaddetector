"""Unit and integration tests for the LinkedIn Lead Generation System."""
import unittest
import tempfile
import os
import gc
from pathlib import Path

from unittest.mock import MagicMock
from src.database.db import Database
from src.database.models import LeadModel, LeadStatus, IntentCategory
from src.database.repository import LeadRepository
from src.discovery.url_utils import is_linkedin_profile_url, normalize_linkedin_url, extract_profile_id
from src.processing.cleaner import DataCleaner
from src.processing.scorer import LeadScorer
from src.enrichment.email_verifier import EmailVerifier
from src.enrichment.mock_provider import MockEnrichmentProvider
from src.exporter.file_export import LeadExporter
from src.ai_extractor.extractor import AIExtractionEngine

class TestLeadSystem(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.db_path = Path(self.temp_dir) / "test_leads.db"
        self.db = Database(self.db_path)
        self.repo = LeadRepository(self.db)
        self.scorer = LeadScorer()

    def tearDown(self):
        gc.collect()
        try:
            if self.db_path.exists():
                self.db_path.unlink(missing_ok=True)
            os.rmdir(self.temp_dir)
        except Exception:
            pass

    def test_url_normalization(self):
        url_dirty = "https://in.linkedin.com/in/john-doe-12345/?miniProfileUrn=urn%3Ali%3Afs_miniProfile&trk=public_profile"
        self.assertTrue(is_linkedin_profile_url(url_dirty))
        clean = normalize_linkedin_url(url_dirty)
        self.assertEqual(clean, "https://www.linkedin.com/in/john-doe-12345/")
        self.assertEqual(extract_profile_id(clean), "john-doe-12345")

    def test_data_cleaner(self):
        raw_name = "Dr. John Doe, PhD (He/Him)"
        full, first, last = DataCleaner.clean_name(raw_name)
        self.assertEqual(full, "Dr. John Doe")
        self.assertEqual(first, "Dr.")
        self.assertEqual(last, "John Doe")

        raw_title = "Co-Founder & CEO at Stripe | Ex-Google"
        title, comp = DataCleaner.clean_title_and_company(raw_title)
        self.assertEqual(title, "Co-Founder & CEO")
        self.assertEqual(comp, "Stripe | Ex-Google")

        raw_loc = "Greater Bengaluru Area"
        loc = DataCleaner.clean_location(raw_loc)
        self.assertEqual(loc, "Bengaluru")

    def test_intent_scoring(self):
        # High intent: CEO in SaaS / Bangalore
        cat_high, score_high, reasons = self.scorer.score_lead(
            designation="Co-Founder & CEO",
            company="Acme SaaS",
            location="Bengaluru",
            headline="Building next-gen AI for B2B SaaS"
        )
        self.assertEqual(cat_high, IntentCategory.HIGH)
        self.assertGreaterEqual(score_high, 65)

        # Medium intent: Team Lead in a non-priority location without target industry
        cat_med, score_med, _ = self.scorer.score_lead(
            designation="Team Lead",
            company="Local Retail Ltd",
            location="Bhopal"
        )
        self.assertEqual(cat_med, IntentCategory.MEDIUM)
        self.assertGreaterEqual(score_med, 40)
        self.assertLess(score_med, 65)

        # Low intent: Intern
        cat_low, score_low, _ = self.scorer.score_lead(
            designation="Summer Intern",
            company="Unknown",
            location="Remote"
        )
        self.assertEqual(cat_low, IntentCategory.LOW)
        self.assertLess(score_low, 40)

    def test_database_duplicate_check_and_upsert(self):
        test_url = "https://www.linkedin.com/in/janedoe/"
        self.assertFalse(self.repo.is_duplicate_url(test_url))

        # Insert discovered
        lead_id = self.repo.insert_discovered_lead(test_url, "janedoe", "query_test")
        self.assertIsNotNone(lead_id)
        self.assertTrue(self.repo.is_duplicate_url(test_url))

        # Re-inserting duplicate must be skipped / return None
        dup_id = self.repo.insert_discovered_lead(test_url, "janedoe", "query_test")
        self.assertIsNone(dup_id)

        # Upsert full details
        full_lead = LeadModel(
            linkedin_url=test_url,
            profile_id="janedoe",
            full_name="Jane Doe",
            first_name="Jane",
            last_name="Doe",
            designation="VP of Product",
            company="Fintech Corp",
            location="Bangalore",
            intent_category=IntentCategory.HIGH,
            intent_score=85,
            status=LeadStatus.SCORED
        )
        self.repo.upsert_scraped_lead(full_lead)

        leads = self.repo.get_leads_for_export(intent="HIGH")
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["full_name"], "Jane Doe")
        self.assertEqual(leads[0]["intent_score"], 85)

        # Test clear_all_data
        counts = self.repo.clear_all_data()
        self.assertEqual(counts["leads"], 1)
        self.assertEqual(len(self.repo.get_leads_for_export()), 0)
        self.assertFalse(self.repo.is_duplicate_url(test_url))

    def test_enrichment_and_verification(self):
        enricher = MockEnrichmentProvider(domain_fallback="stripe.com")
        res = enricher.enrich_lead("Patrick", "Collison", "Stripe", "https://linkedin.com/in/patrick")
        self.assertEqual(res.email, "patrick.collison@stripe.com")
        self.assertEqual(res.email_status, "VERIFIED")
        self.assertTrue(EmailVerifier.is_syntax_valid(res.email))

    def test_file_export(self):
        with tempfile.TemporaryDirectory() as tmp_export_dir:
            exporter = LeadExporter(base_export_dir=tmp_export_dir)
            sample_leads = [
                {
                    "id": 1,
                    "full_name": "Satya Nadella",
                    "designation": "CEO",
                    "company": "Microsoft",
                    "location": "Washington",
                    "intent_category": "HIGH",
                    "intent_score": 90,
                    "linkedin_url": "https://www.linkedin.com/in/satyanadella/"
                }
            ]
            paths = exporter.export_leads(sample_leads, target_date="2026-11-28")
            self.assertTrue(os.path.exists(paths["all_csv"]))
            self.assertTrue(paths["all_csv"].endswith("leads.csv"))

    def test_gemini_rest_extractor_with_fallback(self):
        engine = AIExtractionEngine(api_key="test-key")
        resp_503 = MagicMock(status_code=503, text="high demand")
        resp_200 = MagicMock(status_code=200)
        resp_200.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [
                        {"text": "internal reasoning", "thought": True},
                        {"text": '{"requirement_summary": "Need React dev", "role_or_need_type": "Hiring: React Developer", "person_name": "Asha", "company_name": "WebCo", "email_if_present": "asha@webco.com", "phone_if_present": null, "intent_level": "High", "intent_reason": "Direct hiring post"}'}
                    ]
                }
            }]
        }
        engine.session.post = MagicMock(side_effect=[resp_503, resp_200])

        res = engine.extract_and_filter({
            "author_name": "Asha",
            "author_headline": "Founder at WebCo",
            "company_name": "WebCo",
            "post_text": "Hiring React developer",
            "post_url": "https://www.linkedin.com/feed/update/123"
        })
        self.assertEqual(res.intent_level, "High")
        self.assertEqual(res.role_or_need_type, "Hiring: React Developer")
        self.assertEqual(res.email_if_present, "asha@webco.com")
        self.assertEqual(engine.session.post.call_count, 2)

    def test_web_app_endpoints(self):
        import web_app

        original_db = web_app.DB_PATH
        web_app.DB_PATH = str(self.db_path)
        try:
            html_resp = web_app.serve_dashboard()
            self.assertEqual(html_resp.status_code, 200)
            self.assertIn(b"LinkedIn Lead Generation System", html_resp.body)

            health = web_app.health_check()
            self.assertEqual(health["status"], "ok")

            queries = web_app.get_queries()
            self.assertIn("content", queries)

            status = web_app.get_status()
            self.assertIn("job", status)
            self.assertIn("stats", status)

            leads = web_app.list_leads()
            self.assertEqual(leads["count"], 0)

            csv_resp = web_app.export_csv()
            self.assertEqual(csv_resp.status_code, 200)
            self.assertIn("text/csv", csv_resp.media_type)
        finally:
            web_app.DB_PATH = original_db

    def test_xray_searcher_bing_and_ddg_decode(self):
        import base64
        from src.discovery.xray_searcher import XRaySearcher

        searcher = XRaySearcher(min_delay=0.0, max_delay=0.0)
        encoded = base64.b64encode(b"https://www.linkedin.com/in/rahul-php-dev/").decode().rstrip("=")
        bing_href = f"https://www.bing.com/ck/a?!&&p=123&u=a1{encoded}&ntb=1"
        self.assertEqual(searcher._extract_real_linkedin_url(bing_href), "https://www.linkedin.com/in/rahul-php-dev/")

        ddg_href = "https://duckduckgo.com/l/?uddg=https%3A%2F%2Fin.linkedin.com%2Fin%2Faman-verma-laravel&rut=abc"
        self.assertEqual(searcher._extract_real_linkedin_url(ddg_href), "https://www.linkedin.com/in/aman-verma-laravel/")

if __name__ == "__main__":
    unittest.main()
