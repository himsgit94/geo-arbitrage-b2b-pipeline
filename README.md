# Geo-Arbitrage B2B Multi-Agent Pipeline

A lean, small-to-medium **4-agent B2B client acquisition & micro-demo pipeline** built for India → US/UK/EU AI workflow retainers (\$1,500–\$4,000/month).

## How It Works (6-Agent Pipeline)
1. **Lead Scout (`prompts/01_scout.md`)** — Finds real, independent US/UK/EU SMBs with verified growth-intent signals (active ads, hiring front desk, expanding, or review callback complaints).
2. **Deep Site Enricher & Tailor (`prompts/01b_enricher.md`)** — Checks live website widgets + researches each prospect's domain to extract real team/doctor names, exact opening hours, published fees, and buying-intent signals (`enrichment.json`).
3. **Qualifier & ROI Auditor (`prompts/02_qualifier.md`)** — Scores each enriched lead (0–100) and calibrates the angle (revenue recovery vs. front-desk relief).
4. **Micro-Project Builder (`prompts/03_builder.md`)** — Builds a hyper-personalized, mobile-friendly interactive `demo.html` (with a 3-step 15-second guide) + 1-page `audit.html`.
5. **Outreach Copywriter (`prompts/04_outreach.md`)** — Drafts natural, plain-ASCII human emails, short DM, and 60-second Loom script.
6. **Human Customer-Perspective Reviewer (`prompts/05_human_reviewer.md`)** — Runs the "5-Second Busy Owner Test" on every demo, audit, and email to simplify UX and strip out any AI-sounding language before publishing.
7. **HITL Review Dashboard (`dashboard/index.html`)** — Open directly in your browser or on mobile via GitHub Pages to preview live demos, copy subject/body separately, approve drafts, and export CSV.

## Running Modes (Hybrid)

### Mode 1: Antigravity-Native (Zero Extra API Keys)
Ask Antigravity to run a batch for any niche in `config/niches.json` (e.g., `us_uk_medspa_dental`, `us_uk_home_services`, `us_uk_b2b_agencies`), or run `workflows/run_pipeline.py` via `run_workflow`.

### Mode 2: Standalone Python (Run Locally / Scheduled)
```bash
pip install -r standalone/requirements.txt
copy standalone\.env.example standalone\.env
# Add your GEMINI_API_KEY inside standalone/.env
python standalone/runner.py --niche us_uk_medspa_dental --limit 3
```

## Review & Outreach
Open `dashboard/index.html` in Chrome/Edge. Nothing is auto-sent — approve drafts, record a quick 60-second Loom over `demo.html`, and export approved rows as CSV for Gmail, Instantly, or Smartlead.
