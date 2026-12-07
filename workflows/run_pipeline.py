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
qualifier_prompt_doc = (PROMPTS_DIR / "02_qualifier.md").read_text(encoding="utf-8")
builder_prompt_doc = (PROMPTS_DIR / "03_builder.md").read_text(encoding="utf-8")
outreach_prompt_doc = (PROMPTS_DIR / "04_outreach.md").read_text(encoding="utf-8")

prospect_schema = json.loads((SCHEMAS_DIR / "prospect.schema.json").read_text(encoding="utf-8"))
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

# ---------------- PHASE 2: QUALIFY & AUDIT (PARALLEL) ----------------
phase("2. Qualify & ROI Audit")

audits = await parallel(
    prospects,
    lambda p: agent(
        f"""{qualifier_prompt_doc}

---
NICHE BENCHMARK:
{json.dumps(niche_cfg, indent=2)}

PROSPECT DATA:
{json.dumps(p, indent=2)}

Evaluate this prospect honestly and return JSON conforming to the audit schema.
""",
        schema=audit_schema,
        role=f"Qualify {p['company_name']}",
        model="flash",
    ),
)

qualified_pairs = []
for p, a in zip(prospects, audits):
    log(f"{p['company_name']}: score={a['icp_score']} qualified={a['qualified']}")
    if a.get("qualified"):
        qualified_pairs.append((p, a))

# ---------------- PHASE 3: BUILD MICRO-DEMOS (PARALLEL) ----------------
phase("3. Build Micro-Demos & Audits")

async def build_and_pitch(pair):
    p, a = pair
    slug = p["slug"]
    target_dir = run_dir / slug
    target_dir.mkdir(parents=True, exist_ok=True)

    # Save raw prospect + audit JSON
    (target_dir / "prospect.json").write_text(json.dumps(p, indent=2), encoding="utf-8")
    (target_dir / "audit.json").write_text(json.dumps(a, indent=2), encoding="utf-8")

    demo_path = str(target_dir / "demo.html")
    audit_html_path = str(target_dir / "audit.html")

    build_summary = await agent(
        f"""{builder_prompt_doc}

---
PROSPECT:
{json.dumps(p, indent=2)}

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

ROI AUDIT:
{json.dumps(a, indent=2)}

DEMO SUMMARY:
{build_summary}

Generate the 3-touch email sequence, short DM, and 60s Loom script as JSON.
""",
        schema=outreach_schema,
        role=f"Draft Outreach: {p['company_name']}",
        model="flash",
    )

    (target_dir / "outreach.json").write_text(json.dumps(outreach, indent=2), encoding="utf-8")

    return {
        "slug": slug,
        "prospect": p,
        "audit": a,
        "outreach": outreach,
        "files": {
            "demo_html": f"../outputs/{run_id}/{slug}/demo.html",
            "audit_html": f"../outputs/{run_id}/{slug}/audit.html",
        },
        "status": "pending",
    }

built_items = await parallel(qualified_pairs, build_and_pitch)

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
