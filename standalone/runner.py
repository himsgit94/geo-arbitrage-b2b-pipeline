"""
Standalone Python Runner for the Hybrid Geo-Arbitrage B2B Pipeline.
Uses the official Google GenAI SDK (`google-genai`) + SQLite state and writes
the exact same outputs/manifest.json + manifest.js consumed by dashboard/index.html.

Usage:
    python standalone/runner.py --niche us_uk_medspa_dental --limit 3
"""

import argparse
import datetime
import json
import os
import re
import urllib.request
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

from db import PipelineDB

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "niches.json"
PROMPTS_DIR = ROOT / "prompts"
SCHEMAS_DIR = ROOT / "schemas"
OUTPUTS_DIR = ROOT / "outputs"
DB_PATH = ROOT / "data" / "pipeline.db"

FAST_MODEL = "gemini-2.5-flash"
BUILDER_MODEL = "gemini-2.5-pro"


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_json(text: str) -> dict:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    return json.loads(text)


def extract_html(text: str) -> str:
    text = text.strip()
    fence = re.search(r"```(?:html)?\s*(<!DOCTYPE html>.*</html>)\s*```", text, re.DOTALL | re.IGNORECASE)
    if fence:
        return fence.group(1).strip()
    return text


def run_scout(client: genai.Client, niche_id: str, niche_cfg: dict, limit: int) -> list[dict]:
    prompt_doc = load_text(PROMPTS_DIR / "01_scout.md")
    schema_doc = load_text(SCHEMAS_DIR / "prospect.schema.json")
    prompt = f"""{prompt_doc}

---
TARGET NICHE ({niche_id}):
{json.dumps(niche_cfg, indent=2)}

JSON SCHEMA:
{schema_doc}

Find {limit} real, active US/UK SMB prospects using Google Search.
Return ONLY valid JSON matching the schema.
"""
    response = client.models.generate_content(
        model=FAST_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.3,
        ),
    )
    data = extract_json(response.text)
    return data.get("prospects", [])


KNOWN_WIDGET_SIGNATURES = {
    "Intercom": ["widget.intercom.io", "intercomSettings"],
    "Podium": ["connect.podium.com", "podium-widget"],
    "Tidio": ["code.tidio.co"],
    "Drift": ["js.driftt.com"],
    "Crisp": ["client.crisp.chat"],
    "HubSpot Chat": ["js.hs-scripts.com", "hs-conversations"],
    "Zendesk": ["static.zdassets.com"],
    "Freshchat": ["wchat.freshchat.com"],
    "Calendly": ["assets.calendly.com", "calendly.com/"],
    "Acuity Scheduling": ["acuityscheduling.com"],
    "WhatsApp Widget": ["wa.me/", "api.whatsapp.com", "whatsapp-widget"],
    "Dentally": ["dentally.co"],
    "Cliniko": ["cliniko.com/bookings"],
    "JaneApp": ["janeapp.com"],
}


def scan_live_site_widgets(url: str) -> dict:
    """Lightweight live HTML check to detect existing chat/booking widgets."""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; B2BAuditBot/1.0)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read(250_000).decode("utf-8", errors="ignore").lower()
        found = [
            name
            for name, markers in KNOWN_WIDGET_SIGNATURES.items()
            if any(m.lower() in html for m in markers)
        ]
        return {"reachable": True, "detected_widgets": found or ["None detected"]}
    except Exception as exc:
        return {"reachable": False, "detected_widgets": ["Scan blocked or timed out"], "error": str(exc)}


def run_enricher(client: genai.Client, prospect: dict) -> dict:
    prompt_doc = load_text(PROMPTS_DIR / "01b_enricher.md")
    schema_doc = load_text(SCHEMAS_DIR / "enrichment.schema.json")
    live_scan = scan_live_site_widgets(prospect["website"])
    prompt = f"""{prompt_doc}

---
PROSPECT TO TAILOR:
{json.dumps(prospect, indent=2)}

LIVE HOMEPAGE WIDGET SCAN RESULT:
{json.dumps(live_scan, indent=2)}

JSON SCHEMA:
{schema_doc}

Use Google Search targeting `{prospect['website']}`, Google reviews (looking for callback/booking complaints), active ads/hiring signals, and founder LinkedIn to extract verified team/practitioner names, opening hours, published fees, signature differentiators, buying-intent signals, and the sharpest hyper-personalization hook.
Return ONLY valid JSON matching the schema.
"""
    response = client.models.generate_content(
        model=FAST_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.2,
        ),
    )
    return extract_json(response.text)


def run_qualifier(client: genai.Client, niche_cfg: dict, prospect: dict, enrichment: dict) -> dict:
    prompt_doc = load_text(PROMPTS_DIR / "02_qualifier.md")
    schema_doc = load_text(SCHEMAS_DIR / "audit.schema.json")
    prompt = f"""{prompt_doc}

---
NICHE BENCHMARK:
{json.dumps(niche_cfg, indent=2)}

PROSPECT:
{json.dumps(prospect, indent=2)}

DEEP ENRICHMENT DOSSIER:
{json.dumps(enrichment, indent=2)}

JSON SCHEMA:
{schema_doc}
"""
    response = client.models.generate_content(
        model=FAST_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.2,
        ),
    )
    return extract_json(response.text)


def run_builder(client: genai.Client, prospect: dict, enrichment: dict, audit: dict, out_dir: Path) -> None:
    prompt_doc = load_text(PROMPTS_DIR / "03_builder.md")

    demo_prompt = f"""{prompt_doc}

---
PROSPECT:
{json.dumps(prospect, indent=2)}

DEEP ENRICHMENT DOSSIER (USE THESE EXACT REAL TEAM NAMES, HOURS, FEES & DIFFERENTIATORS):
{json.dumps(enrichment, indent=2)}

ROI AUDIT:
{json.dumps(audit, indent=2)}

Generate ONLY the complete, self-contained `demo.html` file starting with `<!DOCTYPE html>`.
"""
    demo_resp = client.models.generate_content(
        model=BUILDER_MODEL,
        contents=demo_prompt,
        config=types.GenerateContentConfig(temperature=0.4),
    )
    (out_dir / "demo.html").write_text(extract_html(demo_resp.text), encoding="utf-8")

    audit_prompt = f"""{prompt_doc}

---
PROSPECT:
{json.dumps(prospect, indent=2)}

DEEP ENRICHMENT DOSSIER:
{json.dumps(enrichment, indent=2)}

ROI AUDIT:
{json.dumps(audit, indent=2)}

Generate ONLY the complete, self-contained 1-page `audit.html` executive brief starting with `<!DOCTYPE html>`.
Include a link to `./demo.html`.
"""
    audit_resp = client.models.generate_content(
        model=FAST_MODEL,
        contents=audit_prompt,
        config=types.GenerateContentConfig(temperature=0.3),
    )
    (out_dir / "audit.html").write_text(extract_html(audit_resp.text), encoding="utf-8")


def run_outreach(client: genai.Client, prospect: dict, enrichment: dict, audit: dict) -> dict:
    prompt_doc = load_text(PROMPTS_DIR / "04_outreach.md")
    schema_doc = load_text(SCHEMAS_DIR / "outreach.schema.json")
    prompt = f"""{prompt_doc}

---
PROSPECT:
{json.dumps(prospect, indent=2)}

DEEP ENRICHMENT DOSSIER:
{json.dumps(enrichment, indent=2)}

ROI AUDIT:
{json.dumps(audit, indent=2)}

JSON SCHEMA:
{schema_doc}
"""
    response = client.models.generate_content(
        model=FAST_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.5,
        ),
    )
    return extract_json(response.text)


def update_manifest(run_record: dict, usd_to_inr: int) -> None:
    manifest_json = OUTPUTS_DIR / "manifest.json"
    manifest_js = OUTPUTS_DIR / "manifest.js"

    if manifest_json.exists():
        manifest = json.loads(manifest_json.read_text(encoding="utf-8"))
    else:
        manifest = {"usd_to_inr": usd_to_inr, "runs": []}

    manifest["usd_to_inr"] = usd_to_inr
    manifest["runs"] = [r for r in manifest.get("runs", []) if r["run_id"] != run_record["run_id"]]
    manifest["runs"].insert(0, run_record)

    payload = json.dumps(manifest, indent=2)
    manifest_json.write_text(payload, encoding="utf-8")
    manifest_js.write_text(f"window.PIPELINE_MANIFEST = {payload};\n", encoding="utf-8")


def main() -> None:
    load_dotenv(ROOT / "standalone" / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("Missing GEMINI_API_KEY. Copy standalone/.env.example to standalone/.env and add your key.")

    config = json.loads(load_text(CONFIG_PATH))
    parser = argparse.ArgumentParser(description="Hybrid Geo-Arbitrage B2B Multi-Agent Pipeline")
    parser.add_argument("--niche", default=config["default_niche"], choices=list(config["niches"].keys()))
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--run-id", default=datetime.datetime.now().strftime("run-%Y%m%d-%H%M%S"))
    cli_args = parser.parse_args()

    niche_cfg = config["niches"][cli_args.niche]
    usd_to_inr = config.get("usd_to_inr", 84)
    client = genai.Client(api_key=api_key)
    db = PipelineDB(DB_PATH)

    print(f"[1/5] Scouting {cli_args.limit} prospects for '{cli_args.niche}'...")
    prospects = run_scout(client, cli_args.niche, niche_cfg, cli_args.limit)

    run_dir = OUTPUTS_DIR / cli_args.run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    built_items = []

    for prospect in prospects:
        slug = prospect["slug"]
        if db.slug_exists(slug):
            print(f"  - Skipping already-processed prospect: {slug}")
            continue

        print(f"[2/5] Deep-enriching & tailoring {prospect['company_name']}...")
        enrichment = run_enricher(client, prospect)

        print(f"[3/5] Qualifying {prospect['company_name']}...")
        audit = run_qualifier(client, niche_cfg, prospect, enrichment)
        print(f"  -> ICP Score: {audit['icp_score']}/100 | Qualified: {audit['qualified']}")

        if not audit.get("qualified"):
            db.save_prospect(cli_args.run_id, prospect, audit, None, status="disqualified")
            continue

        out_dir = run_dir / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "prospect.json").write_text(json.dumps(prospect, indent=2), encoding="utf-8")
        (out_dir / "enrichment.json").write_text(json.dumps(enrichment, indent=2), encoding="utf-8")
        (out_dir / "audit.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")

        print(f"[4/5] Building hyper-personalized demo.html & audit.html for {prospect['company_name']}...")
        run_builder(client, prospect, enrichment, audit, out_dir)

        print(f"[5/5] Drafting 3-touch outreach & Loom script for {prospect['company_name']}...")
        outreach = run_outreach(client, prospect, enrichment, audit)
        (out_dir / "outreach.json").write_text(json.dumps(outreach, indent=2), encoding="utf-8")

        db.save_prospect(cli_args.run_id, prospect, audit, outreach, status="pending")
        built_items.append(
            {
                "slug": slug,
                "prospect": prospect,
                "enrichment": enrichment,
                "audit": audit,
                "outreach": outreach,
                "files": {
                    "demo_html": f"../outputs/{cli_args.run_id}/{slug}/demo.html",
                    "audit_html": f"../outputs/{cli_args.run_id}/{slug}/audit.html",
                },
                "status": "pending",
            }
        )

    created_at = datetime.datetime.now().isoformat(timespec="seconds")
    db.save_run(cli_args.run_id, created_at, cli_args.niche, "standalone-python", len(prospects), len(built_items))
    db.close()

    run_record = {
        "run_id": cli_args.run_id,
        "created_at": created_at,
        "niche_id": cli_args.niche,
        "niche_label": niche_cfg["label"],
        "engine": "standalone-python",
        "scouted_count": len(prospects),
        "qualified_count": len(built_items),
        "items": built_items,
    }
    update_manifest(run_record, usd_to_inr)
    print(f"\nDone! Open dashboard/index.html to review {len(built_items)} qualified prospect bundle(s).")


if __name__ == "__main__":
    main()
