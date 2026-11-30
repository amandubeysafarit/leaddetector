# LinkedIn Lead Generation System (Python)

Automated Python-based LinkedIn lead discovery, deduplication, scoring, enrichment, and export engine.

---

## 🌟 Key Features

1. **Flexible Inputs**:
   - `data/queries.txt`: Line-by-line keywords, job titles, or direct profile URLs.
   - `data/targets.json`: Structured target profiles with roles, target industries, locations, and limits.
   - CLI flags: `--query`, `--limit`, `--targets-file`.
2. **Duplicate Detection (SQLite)**:
   - $O(1)$ indexed lookup on unique LinkedIn vanity URLs and profile identifiers.
   - Existing profiles are immediately skipped to prevent re-processing and avoid quota consumption.
3. **Data Collection & Cleaning**:
   - Extracts `Full Name`, `First Name`, `Last Name`, `Designation`, `Company`, `Location`, and `Headline`.
   - Normalizes text, strips honorifics/pronouns/suffixes (e.g. `(He/Him)`, `PhD`, `MBA`).
4. **Lead Intent Scoring**:
   - Scores each lead from 0 to 100 based on configurable weights (`config/scoring_rules.json`).
   - Classifies leads into **High Intent (⭐)**, **Medium Intent (🔹)**, and **Low Intent (⚪)** with detailed audit reasons.
5. **Contact Enrichment**:
   - Integrates third-party/pattern-based enrichment for high-intent leads to uncover email and phone.
   - Validates email syntax and domain MX records.
6. **State Tracking & Resume Functionality**:
   - Every lead's state (`DISCOVERED`, `SCRAPED`, `SCORED`, `ENRICHED`, `FAILED`) is saved in SQLite.
   - If a run is interrupted, `python main.py resume` resumes pending tasks seamlessly.
7. **Single Master CSV Auto-Update**:
   - Saari leads (Profile aur Hiring Posts) sirf ek hi file mein save aur update hoti hain: `exports/leads.csv`.
   - Naye leads isi ek CSV mein append/update hote hain bina nayi files ya date folders banaye.


---

## 📁 Project Structure

```text
lead-finder/
├── config/
│   ├── settings.json          # System limits, timeouts, enrichment toggles
│   └── scoring_rules.json     # Weights and keywords for intent classification
├── data/
│   ├── leads.db               # SQLite database
│   ├── queries.txt            # Search queries & direct URLs
│   └── targets.json           # Structured search target criteria
├── exports/
│   └── leads.csv              # Single Master CSV (Auto-updated with all new leads)
├── src/
│   ├── database/              # SQLite connection, models, and repository
│   ├── discovery/             # Input parser, URL normalizer, and safe X-Ray search
│   ├── collector/             # Profile parser with backoff & delays
│   ├── processing/            # Normalizer & lead intent scoring engine
│   ├── enrichment/            # Contact discovery & email verification
│   ├── exporter/              # CSV/JSON file exporter & report generator
│   ├── pipeline.py            # End-to-end execution orchestrator
│   └── cli.py                 # CLI interface
├── main.py                    # Root entrypoint
└── requirements.txt
```

---

## 🚀 Quickstart & Usage

### 1. View Database Stats
```bash
python main.py stats
```

### 2. Run Lead Discovery from targets.json
```bash
python main.py run --targets-file data/targets.json --limit 20
```

### 3. Run with Specific Query via CLI
```bash
python main.py run --query "VP of Engineering SaaS Bangalore" --limit 10
```

### 4. Run Directly from queries.txt
```bash
python main.py run --queries-file data/queries.txt --limit 15
```

### 5. Resume Interrupted Tasks
```bash
python main.py resume --limit 50
```

### 7. AI Post Extraction & Hiring Intent Discovery
```bash
# Scan posts from a JSON file (or feed)
python main.py scan-posts --input data/sample_posts.json

# Scan only High-Intent outreach-ready leads
python main.py scan-posts --input data/sample_posts.json --high-intent-only

# Online discovery via X-Ray query
python main.py scan-posts --query "we are hiring VP of engineering" --limit 10
```

---

## 📊 Post Leads AI Extraction Schema

Har analyzed post record se AI / NLP engine yeh structured fields generate karta hai:
- `requirement_summary` (Concise requirement description)
- `role_or_need_type` (e.g. `Hiring: Founding Engineer`, `Vendor: SDR Agency`)
- `person_name`
- `company_name`
- `email_if_present` (Direct email from post/author)
- `phone_if_present`
- `intent_level` (`High` / `Medium` / `Low`)
- `status` (`OUTREACH_READY` for High Intent)
- `post_url` & `profile_url`

