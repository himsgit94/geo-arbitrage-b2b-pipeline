"""
Antigravity run_workflow orchestrator for the Hybrid Geo-Arbitrage B2B Pipeline.

Usage (inside Antigravity via run_workflow):
    Args: {"niche": "us_uk_medspa_dental", "limit": 3, "run_id": "optional-custom-id"}
"""

import json
import datetime
from pathlib import Path

ROOT = Path(WORKSPACES[0]) if WORKSPACES else Path.cwd()
CONFIG_PATH = ROOT / "config" / "niches.json"
PROMPTS_DIR = ROOT / "prompts"
SCHEMAS_DIR = ROOT / "schemas"
OUTPUTS_DIR = ROOT / "outputs"

config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
niche_id = args.get("niche") or config["default_niche"]
limit = int(args.get("limit", 3))
run_id = args.get("run_id") or datetime.datetime.now().strftime("run-%Y%m%d-%H%M%S")
niche_cfg = config["niches"][niche_id]
usd_to_inr = config.get("usd_to_inr", 84)

scout_prompt_doc = (PROMPTS_DIR / "01_scout.md").read_text(encoding="utf-8")
enricher_prompt_doc = (PROMPTS_DIR / "01b_enricher.md").read_text(encoding="utf-8")
qualifier_prompt_doc = (PROMPTS_DIR / "02_qualifier.md").read_text(encoding="utf-8")
builder_prompt_doc = (PROMPTS_DIR / "03_builder.md").read_text(encoding="utf-8")
outreach_prompt_doc = (PROMPTS_DIR / "04_outreach.md").read_text(encoding="utf-8")
reviewer_prompt_doc = (PROMPTS_DIR / "05_human_reviewer.md").read_text(encoding="utf-8")

prospect_schema = json.loads((SCHEMAS_DIR / "prospect.schema.json").read_text(encoding="utf-8"))
enrichment_schema = json.loads((SCHEMAS_DIR / "enrichment.schema.json").read_text(encoding="utf-8"))
audit_schema = json.loads((SCHEMAS_DIR / "audit.schema.json").read_text(encoding="utf-8"))
outreach_schema = json.loads((SCHEMAS_DIR / "outreach.schema.json").read_text(encoding="utf-8"))

run_dir = OUTPUTS_DIR / run_id
run_dir.mkdir(parents=True, exist_ok=True)

# ---------------- PHASE 1: LEAD SCOUT ----------------
phase("1. Lead Scout")
log(f"Scouting {limit} real prospects for niche={niche_id} (run_id={run_id})")

scout_result = await agent(
    f"""{scout_prompt_doc}

---
TARGET NICHE CONFIG ({niche_id}):
{json.dumps(niche_cfg, indent=2)}

TASK:
Find exactly {limit} real, active, independent US/UK SMB prospects matching this niche.
Use web search / Firecrawl to verify real websites, services, contact channels, and observable intake/automation gaps.
Return JSON conforming to the schema.
""",
    schema=prospect_schema,
    role=f"Lead Scout ({niche_id})",
    type_name="self",
)

prospects = scout_result.get("prospects", [])
log(f"Scouted {len(prospects)} prospects.")

# ---------------- PHASE 1b: DEEP SITE ENRICHMENT & TAILORING (PARALLEL) ----------------
phase("1b. Deep Site Enrichment & Tailoring")

enrichments = await parallel(
    prospects,
    lambda p: agent(
        f"""{enricher_prompt_doc}

---
PROSPECT TO TAILOR:
{json.dumps(p, indent=2)}

Use BOTH:
1. `firecrawl_scrape` on `{p['website']}` (homepage/contact page) to verify live chat/booking widgets (Intercom, Podium, Tidio, Drift, Calendly, WhatsApp, etc.) so we never pitch a widget they already have.
2. Targeted web search (`site:{p['website']}` + Google review complaints / active ads / front-desk hiring + founder LinkedIn) to extract exact team/doctor names, real opening hours & coverage gaps, published fees/pricing, signature tech/differentiators, buying-intent signals, and the sharpest hyper-personalization hook.
Return JSON conforming to the enrichment schema.
""",
        schema=enrichment_schema,
        role=f"Tailor & Enrich {p['company_name']}",
        type_name="self",
    ),
)

# ---------------- PHASE 2: QUALIFY & AUDIT (PARALLEL) ----------------
phase("2. Qualify & ROI Audit")

audits = await parallel(
    list(zip(prospects, enrichments)),
    lambda pair: agent(
        f"""{qualifier_prompt_doc}

---
NICHE BENCHMARK:
{json.dumps(niche_cfg, indent=2)}

PROSPECT DATA:
{json.dumps(pair[0], indent=2)}

DEEP ENRICHMENT DOSSIER:
{json.dumps(pair[1], indent=2)}

Evaluate this prospect honestly using the real enriched facts and return JSON conforming to the audit schema.
""",
        schema=audit_schema,
        role=f"Qualify {pair[0]['company_name']}",
        model="flash",
    ),
)

qualified_triples = []
for p, e, a in zip(prospects, enrichments, audits):
    log(f"{p['company_name']}: score={a['icp_score']} qualified={a['qualified']} | hook={e['hyper_personalization_hook']}")
    if a.get("qualified"):
        qualified_triples.append((p, e, a))

# ---------------- PHASE 3: BUILD MICRO-DEMOS (PARALLEL) ----------------
phase("3. Build Hyper-Personalized Micro-Demos & Audits")

async def build_and_pitch(triple):
    p, e, a = triple
    slug = p["slug"]
    target_dir = run_dir / slug
    target_dir.mkdir(parents=True, exist_ok=True)

    # Save raw prospect + enrichment + audit JSON
    (target_dir / "prospect.json").write_text(json.dumps(p, indent=2), encoding="utf-8")
    (target_dir / "enrichment.json").write_text(json.dumps(e, indent=2), encoding="utf-8")
    (target_dir / "audit.json").write_text(json.dumps(a, indent=2), encoding="utf-8")

    demo_path = str(target_dir / "demo.html")
    audit_html_path = str(target_dir / "audit.html")

    build_summary = await agent(
        f"""{builder_prompt_doc}

---
PROSPECT:
{json.dumps(p, indent=2)}

DEEP ENRICHMENT DOSSIER (USE THESE EXACT REAL TEAM NAMES, HOURS, FEES & DIFFERENTIATORS):
{json.dumps(e, indent=2)}

ROI AUDIT:
{json.dumps(a, indent=2)}

TASK:
Write two self-contained, polished HTML files using write_file:
1. {demo_path}
2. {audit_html_path}

Return a brief 1-sentence confirmation once both files are written.
""",
        schema={"type": "string"},
        role=f"Build Demo: {p['company_name']}",
    )

    outreach = await agent(
        f"""{outreach_prompt_doc}

---
PROSPECT:
{json.dumps(p, indent=2)}

DEEP ENRICHMENT DOSSIER:
{json.dumps(e, indent=2)}

ROI AUDIT:
{json.dumps(a, indent=2)}

DEMO SUMMARY:
{build_summary}

Generate the hyper-personalized 3-touch email sequence, short DM, and 60s Loom script as JSON.
""",
        schema=outreach_schema,
        role=f"Draft Outreach: {p['company_name']}",
        model="flash",
    )

    (target_dir / "outreach.json").write_text(json.dumps(outreach, indent=2), encoding="utf-8")

    # Stage 5: Human Customer-Perspective Reviewer ("5-Second Busy Owner Test")
    review_notes = await agent(
        f"""{reviewer_prompt_doc}

---
FILES TO REVIEW & SIMPLIFY IF NEEDED:
1. {demo_path}
2. {audit_html_path}
3. {str(target_dir / "outreach.json")}

Read these files as a busy {p['company_name']} owner opening them on your phone.
Ensure there is a clear 3-step 'How to Try This in 15 Seconds' guide at the top of demo.html, warm human language, zero AI clichés, and zero encoding issues. Edit any file that needs improvement, then return a 1-sentence summary.
""",
        schema={"type": "string"},
        role=f"Human Reviewer: {p['company_name']}",
        model="flash",
    )
    outreach = json.loads((target_dir / "outreach.json").read_text(encoding="utf-8"))
    log(f"Human Review ({p['company_name']}): {review_notes}")

    return {
        "slug": slug,
        "prospect": p,
        "enrichment": e,
        "audit": a,
        "outreach": outreach,
        "files": {
            "demo_html": f"../outputs/{run_id}/{slug}/demo.html",
            "audit_html": f"../outputs/{run_id}/{slug}/audit.html",
        },
        "status": "pending",
    }

built_items = await parallel(qualified_triples, build_and_pitch)

# ---------------- PHASE 4: UPDATE MANIFEST ----------------
phase("4. Register in Review Dashboard")

manifest_json_path = OUTPUTS_DIR / "manifest.json"
manifest_js_path = OUTPUTS_DIR / "manifest.js"

if manifest_json_path.exists():
    manifest = json.loads(manifest_json_path.read_text(encoding="utf-8"))
else:
    manifest = {"usd_to_inr": usd_to_inr, "runs": []}

run_record = {
    "run_id": run_id,
    "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
    "niche_id": niche_id,
    "niche_label": niche_cfg["label"],
    "engine": "antigravity-workflow",
    "scouted_count": len(prospects),
    "qualified_count": len(built_items),
    "items": built_items,
}

manifest["usd_to_inr"] = usd_to_inr
manifest["runs"] = [r for r in manifest.get("runs", []) if r["run_id"] != run_id]
manifest["runs"].insert(0, run_record)

manifest_text = json.dumps(manifest, indent=2)
manifest_json_path.write_text(manifest_text, encoding="utf-8")
manifest_js_path.write_text(f"window.PIPELINE_MANIFEST = {manifest_text};\n", encoding="utf-8")

log(f"Completed run {run_id}: {len(built_items)}/{len(prospects)} qualified & built.")
print(json.dumps({"run_id": run_id, "qualified": len(built_items), "manifest": str(manifest_json_path)}, indent=2))
