"""Command Line Interface for LinkedIn Lead Generation System."""
import argparse
import sys
import os
import json
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.pipeline import LeadPipeline
from src.discovery.input_parser import InputParser, SearchTarget
from src.database.repository import LeadRepository
from src.database.db import Database
from src.exporter.file_export import LeadExporter
from src.collector.post_collector import PostCollector

def handle_run(args):
    pipeline = LeadPipeline(db_path=args.db)
    targets = []

    if args.query:
        targets.append(SearchTarget(raw_query=args.query, limit=args.limit))
        source_label = f"cli_query: '{args.query}'"
    elif args.targets_file:
        targets = InputParser.parse_targets_json(args.targets_file, default_limit=args.limit)
        source_label = f"file: {args.targets_file}"
    elif args.queries_file:
        targets = InputParser.parse_queries_file(args.queries_file, default_limit=args.limit)
        source_label = f"file: {args.queries_file}"
    else:
        # Default fallback to queries.txt if exists
        default_q = Path("data/queries.txt")
        if default_q.exists():
            targets = InputParser.parse_queries_file(default_q, default_limit=args.limit)
            source_label = "default: data/queries.txt"
        else:
            print("[!] Please specify --query, --targets-file, or --queries-file")
            return

    pipeline.run_from_targets(
        targets=targets,
        limit=args.limit,
        enrich_high_intent=not args.no_enrich,
        source_label=source_label
    )

def handle_resume(args):
    pipeline = LeadPipeline(db_path=args.db)
    pipeline.resume_pending(limit=args.limit, enrich_high_intent=not args.no_enrich)

def handle_stats(args):
    repo = LeadRepository(Database(args.db))
    stats = repo.get_overall_stats()
    print("\n==================================================")
    print("        DATABASE LEADS OVERVIEW & STATISTICS      ")
    print("==================================================")
    print(f" Total Leads in DB       : {stats['total_leads']}")
    print(f" High Intent Leads (⭐)  : {stats['high_intent']}")
    print(f" Medium Intent Leads (🔹): {stats['medium_intent']}")
    print(f" Low Intent Leads (⚪)   : {stats['low_intent']}")
    print(f" Unknown Intent Leads    : {stats['unknown_intent']}")
    print(f" Enriched Contacts (📧)  : {stats['enriched_contacts']}")
    print("--------------------------------------------------")
    print(" Status Breakdown:")
    for status, count in stats['status_breakdown'].items():
        print(f"   {status:<15}: {count}")

    if "total_post_leads" in stats and stats["total_post_leads"] > 0:
        print("--------------------------------------------------")
        print(f" Total Post Leads (AI)   : {stats['total_post_leads']}")
        print(" Post Intent Breakdown:")
        for intent, count in stats.get("post_intent_breakdown", {}).items():
            print(f"   {intent:<15}: {count}")
    print("==================================================\n")

def handle_export(args):
    repo = LeadRepository(Database(args.db))
    leads = repo.get_leads_for_export(intent=getattr(args, "intent", None))
    posts = repo.get_post_leads_for_export(intent_level=getattr(args, "intent", None))
    if not leads and not posts:
        print("[!] No leads found in database to export.")
        return

    exporter = LeadExporter()
    if leads:
        exporter.update_master_csv(leads, lead_type="Profile")
    if posts:
        exporter.update_master_csv(posts, lead_type="Post")
    print(f"[✓] Master CSV file ready: {exporter.master_csv_path}")

def handle_clear(args):
    repo = LeadRepository(Database(args.db))
    confirm = getattr(args, "yes", False)
    if not confirm:
        ans = input("\n⚠️ Are you sure you want to CLEAR all leads from the Database & CSV? (y/N): ").strip().lower()
        if ans not in ("y", "yes"):
            print("Action cancelled.")
            return

    counts = repo.clear_all_data()
    print(f"\n[✓] Database cleared successfully!")
    print(f"    - Removed {counts['leads']} profile leads")
    print(f"    - Removed {counts['posts']} post leads")

    # Reset exports/leads.csv
    csv_path = Path("exports/leads.csv")
    if csv_path.exists():
        try:
            csv_path.unlink()
            print(f"    - Cleared/Deleted {csv_path}")
        except Exception as e:
            print(f"    - Note: Could not delete {csv_path} (is it open in Excel?): {e}")

def handle_scan_posts(args):
    pipeline = LeadPipeline(db_path=args.db)
    collector = PostCollector()
    posts = []

    if getattr(args, "query", None):
        print(f"[🔍] Searching LinkedIn posts for query: '{args.query}'...")
        posts = collector.discover_posts_online(args.query, limit=args.limit)
    elif getattr(args, "input", None) and str(args.input).endswith(".json"):
        if Path(args.input).exists():
            with open(args.input, "r", encoding="utf-8") as f:
                posts = json.load(f)
    else:
        # Default: Reads keywords directly from queries.txt!
        input_file = getattr(args, "input", None) or "data/queries.txt"
        queries = collector.load_posts_from_queries_file(input_file)
        if not queries:
            print(f"[!] No keywords found in {input_file}. Please add search keywords there!")
            return
        
        print(f"[📋] Loaded {len(queries)} search keywords from {input_file}")
        for q in queries:
            print(f"  🔍 Searching LinkedIn posts for: '{q}'...")
            found = collector.discover_posts_online(q, limit=args.limit)
            posts.extend(found)

    if not posts:
        # Fallback to sample posts if network didn't return any new live posts
        sample_p = Path("data/sample_posts.json")
        if sample_p.exists():
            print("[ℹ️] Reading posts from data/sample_posts.json...")
            with open(sample_p, "r", encoding="utf-8") as f:
                posts = json.load(f)

    pipeline.process_posts(posts, high_intent_only=args.high_intent_only)

def interactive_menu():
    """Friendly interactive terminal menu when no arguments are passed."""
    while True:
        print("\n" + "="*58)
        print("          🚀 LINKEDIN LEAD GENERATION SYSTEM              ")
        print("="*58)
        print("  [1] 🎯 Search Leads & Profiles (from data/queries.txt)")
        print("  [2] 🤖 Search Hiring & Need Posts (from data/queries.txt)")
        print("  [3] 📊 View Database Leads & Statistics")
        print("  [4] 💾 Export All High-Intent Leads to CSV")
        print("  [5] 🗑️ Clear Database & Reset Leads")
        print("  [0] ❌ Exit")
        print("="*58)
        
        choice = input("👉 Enter choice (0-5): ").strip()
        
        if choice == "1":
            class Args1:
                db = "data/leads.db"
                query = None
                queries_file = "data/queries.txt"
                targets_file = None
                limit = 20
                no_enrich = False
            handle_run(Args1)
        elif choice == "2":
            class Args2:
                db = "data/leads.db"
                input = "data/queries.txt"
                query = None
                limit = 10
                high_intent_only = False
            handle_scan_posts(Args2)
        elif choice == "3":
            class Args3:
                db = "data/leads.db"
            handle_stats(Args3)
        elif choice == "4":
            class Args4:
                db = "data/leads.db"
                intent = "HIGH"
                date = None
            handle_export(Args4)
        elif choice == "5":
            class Args5:
                db = "data/leads.db"
                yes = False
            handle_clear(Args5)
        elif choice in ("0", "exit", "q"):
            print("\n👋 Goodbye! System closed.\n")
            break
        else:
            print("\n[!] Invalid choice, please enter 1, 2, 3, 4, 5, or 0.")

def main():
    parser = argparse.ArgumentParser(
        description="LinkedIn Lead Generation System - Automated discovery, duplicate check, scoring & export"
    )
    parser.add_argument("--db", default="data/leads.db", help="Path to SQLite database")

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Command: run
    run_parser = subparsers.add_parser("run", help="Run lead discovery and collection pipeline")
    run_parser.add_argument("--query", "-q", help="Search keyword or profile URL")
    run_parser.add_argument("--queries-file", "-f", help="Path to queries.txt file")
    run_parser.add_argument("--targets-file", "-t", help="Path to targets.json file")
    run_parser.add_argument("--limit", "-l", type=int, default=20, help="Max leads to process")
    run_parser.add_argument("--no-enrich", action="store_true", help="Skip contact enrichment for high intent leads")

    # Command: resume
    resume_parser = subparsers.add_parser("resume", help="Resume interrupted lead collection from DB")
    resume_parser.add_argument("--limit", "-l", type=int, default=50, help="Max pending leads to resume")
    resume_parser.add_argument("--no-enrich", action="store_true", help="Skip contact enrichment")

    # Command: stats
    subparsers.add_parser("stats", help="Display lead counts, intent breakdown, and database statistics")

    # Command: scan-posts
    scan_parser = subparsers.add_parser("scan-posts", help="Run AI extraction & filtering on LinkedIn posts")
    scan_parser.add_argument("--input", "-i", help="Path to raw posts JSON file")
    scan_parser.add_argument("--query", "-q", help="Search keyword for posts (e.g. 'we are hiring VP SaaS')")
    scan_parser.add_argument("--limit", "-l", type=int, default=10, help="Max posts to discover/process")
    scan_parser.add_argument("--high-intent-only", action="store_true", help="Export only High Intent leads")

    # Command: export
    export_parser = subparsers.add_parser("export", help="Export leads to CSV/JSON")
    export_parser.add_argument("--intent", choices=["HIGH", "MEDIUM", "LOW"], help="Filter by intent level")
    export_parser.add_argument("--date", help="Filter by date (YYYY-MM-DD)")

    # Command: clear
    clear_parser = subparsers.add_parser("clear", help="Clear all leads from database and reset CSV")
    clear_parser.add_argument("-y", "--yes", action="store_true", help="Skip confirmation prompt")

    args = parser.parse_args()

    if not args.command:
        interactive_menu()
        return

    if args.command == "run":
        handle_run(args)
    elif args.command == "resume":
        handle_resume(args)
    elif args.command == "stats":
        handle_stats(args)
    elif args.command == "scan-posts":
        handle_scan_posts(args)
    elif args.command == "export":
        handle_export(args)
    elif args.command == "clear":
        handle_clear(args)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
