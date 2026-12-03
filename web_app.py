"""FastAPI Web Server & Dashboard Backend for LinkedIn Lead Generation System.
Deployable locally (uvicorn web_app:app --reload) and on Render free tier.
"""
import csv
import hashlib
import io
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from src.collector.post_collector import PostCollector
from src.database.db import Database
from src.database.repository import LeadRepository
from src.discovery.input_parser import SearchTarget
from src.discovery.url_utils import is_linkedin_profile_url
from src.exporter.file_export import MASTER_COLUMNS
from src.pipeline import LeadPipeline

load_dotenv()

DB_PATH = os.getenv("DB_PATH", "data/leads.db")
QUERIES_FILE = Path("data/queries.txt")
TEMPLATE_PATH = Path("templates/index.html")
MASTER_CSV_PATH = Path("exports/leads.csv")

app = FastAPI(
    title="LinkedIn Lead Generation System",
    description="Web dashboard for LinkedIn Lead & Hiring Post Discovery with Gemini AI Extraction",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Thread-safe background job state
_job_lock = threading.Lock()
_job_state: Dict[str, Any] = {
    "running": False,
    "mode": None,
    "progress": "Idle - Ready to start",
    "started_at": None,
    "finished_at": None,
    "logs": [],
    "last_summary": None,
    "error": None,
}


def _append_log(message: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    with _job_lock:
        _job_state["progress"] = message
        _job_state["logs"].append(f"[{ts}] {message}")
        if len(_job_state["logs"]) > 50:
            _job_state["logs"] = _job_state["logs"][-50:]


def _get_repo() -> LeadRepository:
    return LeadRepository(Database(DB_PATH))


def _normalize_unified_leads(repo: LeadRepository) -> List[Dict[str, Any]]:
    """Combines profile leads and post leads into a unified format for the UI and CSV export."""
    unified: List[Dict[str, Any]] = []

    for item in repo.get_leads_for_export():
        unified.append({
            "name": item.get("full_name") or "Unknown",
            "company": item.get("company") or "N/A",
            "role_or_need": item.get("designation") or "Professional",
            "requirement_summary": item.get("headline") or item.get("scoring_reasons") or "",
            "intent_level": (item.get("intent_category") or "LOW").upper(),
            "score": item.get("intent_score") or 0,
            "email": item.get("email") or "",
            "phone": item.get("phone") or "",
            "url": item.get("linkedin_url") or "",
            "type": "Profile Lead",
            "date_added": item.get("created_at") or "",
        })

    for item in repo.get_post_leads_for_export():
        unified.append({
            "name": item.get("person_name") or item.get("author_name") or "Unknown",
            "company": item.get("company_name") or "N/A",
            "role_or_need": item.get("role_or_need_type") or "Client Need",
            "requirement_summary": item.get("requirement_summary") or item.get("post_text") or "",
            "intent_level": (item.get("intent_level") or "LOW").upper(),
            "score": 90 if (item.get("intent_level") or "").lower() == "high" else (60 if (item.get("intent_level") or "").lower() == "medium" else 20),
            "email": item.get("email_if_present") or "",
            "phone": item.get("phone_if_present") or "",
            "url": item.get("post_url") or item.get("profile_url") or "",
            "type": "Post Hiring/Need",
            "date_added": item.get("created_at") or "",
        })

    # Sort High -> Medium -> Low, then newest date
    rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    unified.sort(key=lambda x: (rank.get(x["intent_level"], 0), x["date_added"]), reverse=True)
    return unified


class QueriesPayload(BaseModel):
    content: str = ""


class RunRequest(BaseModel):
    queries_text: str = Field(default="", description="Line-separated keywords or LinkedIn URLs")
    run_profiles: bool = Field(default=True, description="Option [1] Search Leads & Profiles")
    run_posts: bool = Field(default=False, description="Option [2] Search Hiring & Need Posts")
    raw_post_text: str = Field(default="", description="Optional raw LinkedIn post text for direct Gemini AI extraction")
    limit: int = Field(default=10, ge=1, le=50)
    save_queries: bool = Field(default=True, description="Save queries_text to data/queries.txt")


def _parse_lines(text: str) -> List[str]:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def _execute_pipeline_job(req: RunRequest) -> None:
    summary: Dict[str, Any] = {"profiles": None, "posts": None}
    try:
        lines = _parse_lines(req.queries_text)
        pipeline = LeadPipeline(db_path=DB_PATH)

        if req.save_queries and req.queries_text.strip():
            QUERIES_FILE.parent.mkdir(parents=True, exist_ok=True)
            QUERIES_FILE.write_text(req.queries_text.strip() + "\n", encoding="utf-8")

        # Option [1]: Search Leads & Profiles
        if req.run_profiles:
            if not lines:
                _append_log("Option [1] skipped: No keywords or LinkedIn URLs provided.")
            else:
                _append_log(f"Option [1] Running Profile Lead Discovery for {len(lines)} inputs...")
                targets: List[SearchTarget] = []
                for line in lines:
                    if is_linkedin_profile_url(line):
                        targets.append(SearchTarget(direct_urls=[line], limit=1))
                    else:
                        targets.append(SearchTarget(raw_query=line, limit=req.limit))

                prof_stats = pipeline.run_from_targets(
                    targets,
                    limit=req.limit,
                    enrich_high_intent=True,
                    source_label="web_dashboard",
                )
                summary["profiles"] = prof_stats
                _append_log(
                    f"Option [1] Done: {prof_stats.get('scored_count', 0)} leads processed "
                    f"(High: {prof_stats.get('high_intent_count', 0)}, "
                    f"Skipped Duplicates: {prof_stats.get('duplicates_skipped', 0)})."
                )

        # Option [2]: Search Hiring & Need Posts OR Analyze Pasted Post Text
        if req.run_posts or req.raw_post_text.strip():
            posts_to_process: List[Dict[str, Any]] = []

            if req.raw_post_text.strip():
                chunks = [c.strip() for c in req.raw_post_text.split("---") if c.strip()]
                _append_log(f"Option [2] Analyzing {len(chunks)} pasted LinkedIn post(s) with Gemini AI...")
                for idx, chunk in enumerate(chunks, 1):
                    digest = hashlib.sha1(chunk.encode("utf-8")).hexdigest()[:10]
                    posts_to_process.append({
                        "post_url": f"https://www.linkedin.com/feed/update/pasted-{digest}/",
                        "profile_url": "",
                        "author_name": f"LinkedIn Author #{idx}",
                        "author_headline": "",
                        "company_name": "",
                        "post_text": chunk,
                    })

            if req.run_posts:
                keyword_lines = [ln for ln in lines if not is_linkedin_profile_url(ln)]
                if keyword_lines:
                    collector = PostCollector()
                    for kw in keyword_lines:
                        _append_log(f"Option [2] Searching hiring/need posts for: '{kw}'...")
                        found = collector.discover_posts_online(kw, limit=min(req.limit, 5))
                        posts_to_process.extend(found)
                elif not posts_to_process:
                    _append_log("Option [2] skipped: Add search keywords or paste post text.")

            if posts_to_process:
                _append_log(f"Running Gemini AI extraction on {len(posts_to_process)} post(s)...")
                post_stats = pipeline.process_posts(posts_to_process, high_intent_only=False)
                summary["posts"] = post_stats
                _append_log(
                    f"Option [2] Done: {post_stats.get('processed', 0)} new post leads "
                    f"(High Intent: {post_stats.get('high_intent', 0)})."
                )

        with _job_lock:
            _job_state["last_summary"] = summary
            _job_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
            _job_state["running"] = False
            _job_state["progress"] = "Completed successfully!"
    except Exception as exc:
        _append_log(f"Error: {exc}")
        with _job_lock:
            _job_state["error"] = str(exc)
            _job_state["finished_at"] = datetime.now().isoformat(timespec="seconds")
            _job_state["running"] = False


@app.get("/", response_class=HTMLResponse)
def serve_dashboard():
    if not TEMPLATE_PATH.exists():
        raise HTTPException(status_code=404, detail="templates/index.html not found")
    return HTMLResponse(content=TEMPLATE_PATH.read_text(encoding="utf-8"))


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "gemini_configured": bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),
    }


@app.get("/api/queries")
def get_queries():
    if QUERIES_FILE.exists():
        return {"content": QUERIES_FILE.read_text(encoding="utf-8")}
    return {"content": "Laravel Developer\nPHP Developer\nFull Stack Web Developer\n"}


@app.post("/api/queries")
def save_queries(payload: QueriesPayload):
    QUERIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    QUERIES_FILE.write_text(payload.content.strip() + "\n", encoding="utf-8")
    return {"saved": True}


@app.post("/api/run")
def start_run(req: RunRequest):
    if not req.run_profiles and not req.run_posts and not req.raw_post_text.strip():
        raise HTTPException(status_code=400, detail="Kam se kam ek option tick karein ya post text paste karein.")

    with _job_lock:
        if _job_state["running"]:
            raise HTTPException(status_code=409, detail="Ek search run pehle se chal raha hai. Kripya wait karein.")
        _job_state["running"] = True
        _job_state["error"] = None
        _job_state["last_summary"] = None
        _job_state["started_at"] = datetime.now().isoformat(timespec="seconds")
        _job_state["finished_at"] = None
        _job_state["logs"] = []
        modes = []
        if req.run_profiles:
            modes.append("Profiles")
        if req.run_posts or req.raw_post_text.strip():
            modes.append("Posts (AI)")
        _job_state["mode"] = " + ".join(modes)
        _job_state["progress"] = "Starting pipeline..."

    worker = threading.Thread(target=_execute_pipeline_job, args=(req,), daemon=True)
    worker.start()
    return {"started": True, "mode": _job_state["mode"]}


@app.get("/api/status")
def get_status():
    stats = _get_repo().get_overall_stats()
    with _job_lock:
        job_copy = dict(_job_state)
        job_copy["logs"] = list(_job_state["logs"])
    return {"job": job_copy, "stats": stats}


@app.get("/api/leads")
def list_leads(intent: Optional[str] = None, lead_type: Optional[str] = None, q: Optional[str] = None):
    leads = _normalize_unified_leads(_get_repo())

    if intent and intent.upper() in ("HIGH", "MEDIUM", "LOW"):
        target_intent = intent.upper()
        leads = [item for item in leads if item["intent_level"] == target_intent]

    if lead_type and lead_type.lower() in ("profile", "post"):
        needle = "profile" if lead_type.lower() == "profile" else "post"
        leads = [item for item in leads if needle in item["type"].lower()]

    if q and q.strip():
        term = q.strip().lower()
        leads = [
            item for item in leads
            if term in item["name"].lower()
            or term in item["company"].lower()
            or term in item["role_or_need"].lower()
            or term in item["requirement_summary"].lower()
            or term in item["email"].lower()
        ]

    return {"count": len(leads), "leads": leads}


@app.get("/api/export/csv")
def export_csv(intent: Optional[str] = None):
    leads = _normalize_unified_leads(_get_repo())
    if intent and intent.upper() in ("HIGH", "MEDIUM", "LOW"):
        target_intent = intent.upper()
        leads = [item for item in leads if item["intent_level"] == target_intent]
        filename = f"linkedin_leads_{target_intent.lower()}.csv"
    else:
        filename = "linkedin_leads_all.csv"

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=MASTER_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in leads:
        writer.writerow({col: row.get(col, "") for col in MASTER_COLUMNS})

    csv_bytes = ("\ufeff" + buffer.getvalue()).encode("utf-8")
    return StreamingResponse(
        io.BytesIO(csv_bytes),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/clear")
def clear_database():
    with _job_lock:
        if _job_state["running"]:
            raise HTTPException(status_code=409, detail="Search chalte samay database clear nahi kar sakte.")

    counts = _get_repo().clear_all_data()
    if MASTER_CSV_PATH.exists():
        try:
            MASTER_CSV_PATH.unlink()
        except Exception:
            pass

    _append_log(f"Database cleared: removed {counts['leads']} profiles & {counts['posts']} post leads.")
    return JSONResponse({"cleared": True, "removed": counts})


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("web_app:app", host="0.0.0.0", port=port, reload=False)
