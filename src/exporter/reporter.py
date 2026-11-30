"""Execution summary report generator.
Formats execution summary for terminal output without creating extra text files.
"""
from datetime import datetime
from typing import Dict, Any, Optional

class ExecutionReporter:
    def __init__(self, base_export_dir: str = "exports"):
        pass

    def generate_report(self, run_id: str, stats: Dict[str, Any], target_date: Optional[str] = None) -> str:
        lines = [
            "==================================================================",
            "             LINKEDIN LEAD GENERATION SYSTEM REPORT              ",
            "==================================================================",
            f"Execution Run ID   : {run_id}",
            f"Timestamp          : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"Input Source       : {stats.get('source_info', 'N/A')}",
            "------------------------------------------------------------------",
            " METRIC                           | COUNT                         ",
            "------------------------------------------------------------------",
            f" Total Discovered Profiles        | {stats.get('total_discovered', 0):<30}",
            f" Duplicates Skipped (DB Check)    | {stats.get('duplicates_skipped', 0):<30}",
            f" New Profiles Processed           | {stats.get('scraped_count', 0):<30}",
            f" Total Scored Leads               | {stats.get('scored_count', 0):<30}",
            "------------------------------------------------------------------",
            " INTENT BREAKDOWN                                                 ",
            "------------------------------------------------------------------",
            f" [HIGH INTENT]                    | {stats.get('high_intent_count', 0):<30}",
            f" [MEDIUM INTENT]                  | {stats.get('medium_intent_count', 0):<30}",
            f" [LOW INTENT]                     | {stats.get('low_intent_count', 0):<30}",
            "------------------------------------------------------------------",
            " ENRICHMENT & RELIABILITY                                         ",
            "------------------------------------------------------------------",
            f" Enriched Contacts (Email/Phone)  | {stats.get('enriched_count', 0):<30}",
            f" Errors / Failures                | {stats.get('failed_count', 0):<30}",
            "==================================================================",
            " Status                           : COMPLETED SUCCESSFULLY",
            "=================================================================="
        ]

        return "\n".join(lines)
