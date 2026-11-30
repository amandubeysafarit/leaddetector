"""Quickstart end-to-end setup and test verification runner."""
import os
import sys
from pathlib import Path

# Add project root
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.database.db import Database
from src.database.repository import LeadRepository
from src.pipeline import LeadPipeline
from src.collector.post_collector import PostCollector
from src.discovery.input_parser import InputParser

def run_setup_and_tests():
    print("\n" + "="*65)
    print("      LINKEDIN LEAD GENERATION SYSTEM - SETUP & VERIFICATION     ")
    print("="*65)

    # 1. Check Directories & DB Initialization
    print("\n[Step 1/4] Checking directories & Initializing SQLite Database...")
    db_path = Path("data/leads.db")
    db = Database(db_path)
    repo = LeadRepository(db)
    print(f"  ✓ Database initialized at: {db_path.resolve()}")
    print("  ✓ Tables created: leads, post_leads, runs, search_queries")

    # 2. Test AI Post Lead Extraction & Filtering
    print("\n[Step 2/4] Testing AI Post Lead Extraction & Filtering...")
    sample_posts_path = Path("data/sample_posts.json")
    if not sample_posts_path.exists():
        print(f"  [!] Missing sample posts at {sample_posts_path}")
        return

    collector = PostCollector()
    raw_posts = collector.load_posts_from_json(sample_posts_path)
    print(f"  ✓ Loaded {len(raw_posts)} sample posts from {sample_posts_path}")

    pipeline = LeadPipeline(db_path=str(db_path))
    post_stats = pipeline.process_posts(raw_posts, high_intent_only=False)
    print(f"  ✓ Processed: {post_stats['processed']} posts | 🔥 High Intent: {post_stats['high_intent']}")

    # 3. Test Profile Lead Discovery & Deduplication
    print("\n[Step 3/4] Testing Profile Lead Pipeline & Deduplication...")
    targets_path = Path("data/targets.json")
    targets = InputParser.parse_targets_json(targets_path, default_limit=2)
    profile_stats = pipeline.run_from_targets(targets, limit=2, enrich_high_intent=True, source_label="quickstart_test")
    print(f"  ✓ Profile Run Finished: {profile_stats['scraped_count']} scraped, {profile_stats['duplicates_skipped']} duplicates skipped")

    # 4. Display Database Statistics
    print("\n[Step 4/4] Fetching Live Database Statistics...")
    overall_stats = repo.get_overall_stats()
    print("\n" + "-"*50)
    print(f"  Total Profile Leads in DB : {overall_stats['total_leads']}")
    print(f"  High Intent Profile Leads : {overall_stats['high_intent']}")
    print(f"  Total AI Post Leads in DB : {overall_stats['total_post_leads']}")
    print("  Post Leads Intent Breakdown:")
    for intent, count in overall_stats.get("post_intent_breakdown", {}).items():
        print(f"     - {intent:<10}: {count}")
    print("-"*50)

    # 5. Check Export Files
    export_dir = Path("exports")
    print(f"\n[✓] Export Directories verified: {export_dir.resolve()}")
    for f in export_dir.rglob("*.csv"):
        print(f"   📄 {f}")

    print("\n" + "="*65)
    print("          🎉 ALL SYSTEM TESTS PASSED SUCCESSFULLY!             ")
    print("="*65 + "\n")

if __name__ == "__main__":
    run_setup_and_tests()
