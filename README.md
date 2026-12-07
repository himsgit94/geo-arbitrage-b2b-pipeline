# Geo-Arbitrage B2B Multi-Agent Pipeline

A lean, small-to-medium **4-agent B2B client acquisition & micro-demo pipeline** built for India → US/UK/EU AI workflow retainers (\$1,500–\$4,000/month).

## How It Works
1. **Lead Scout (`prompts/01_scout.md`)** — Finds real, independent US/UK/EU SMBs and verifies concrete website/intake gaps.
2. **Qualifier & ROI Auditor (`prompts/02_qualifier.md`)** — Scores each lead (0–100) and computes conservative monthly recovered-revenue math.
3. **Micro-Project Builder (`prompts/03_builder.md`)** — Builds a custom, branded interactive `demo.html` + 1-page `audit.html` for every qualified lead.
4. **Outreach Copywriter (`prompts/04_outreach.md`)** — Drafts a natural 3-touch email sequence, LinkedIn/contact-form DM, and 60-second Loom script.
5. **HITL Review Dashboard (`dashboard/index.html`)** — Open directly in your browser to preview live demos, edit/approve drafts, and export approved leads to CSV.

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
