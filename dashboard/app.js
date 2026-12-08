(() => {
  const STORAGE_KEY = "geo_arb_pipeline_state_v1";
  let manifest = null;
  let currentRunId = null;
  let selectedSlug = null;
  let activeTab = "overview";
  let savedState = loadLocalState();

  function loadLocalState() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    } catch {
      return {};
    }
  }

  function persistLocalState() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(savedState));
  }

  function getItemStatus(slug, fallback) {
    return savedState[slug]?.status || fallback || "pending";
  }

  function setItemStatus(slug, status) {
    savedState[slug] = { ...(savedState[slug] || {}), status };
    persistLocalState();
    renderAll();
    showToast(`Marked as ${status.toUpperCase()}`);
  }

  function getDraftOverride(slug, key, fallback) {
    return savedState[slug]?.drafts?.[key] ?? fallback;
  }

  function setDraftOverride(slug, key, value) {
    savedState[slug] = {
      ...(savedState[slug] || {}),
      drafts: { ...(savedState[slug]?.drafts || {}), [key]: value },
    };
    persistLocalState();
  }

  function showToast(msg) {
    const toast = document.getElementById("toast");
    toast.textContent = msg;
    toast.classList.remove("hidden");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toast.classList.add("hidden"), 2200);
  }

  function formatINR(usd, rate) {
    const inr = usd * rate;
    if (inr >= 100000) return `₹${(inr / 100000).toFixed(2)}L`;
    return `₹${inr.toLocaleString("en-IN")}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function init() {
    if (window.PIPELINE_MANIFEST) {
      manifest = window.PIPELINE_MANIFEST;
    } else {
      try {
        const res = await fetch("../outputs/manifest.json");
        manifest = await res.json();
      } catch {
        manifest = { usd_to_inr: 84, runs: [] };
      }
    }

    const runSelect = document.getElementById("runSelect");
    runSelect.innerHTML = "";
    if (!manifest.runs || manifest.runs.length === 0) {
      document.getElementById("prospectList").innerHTML =
        `<div class="empty-state">No pipeline runs found yet. Run the pilot batch to populate leads.</div>`;
      return;
    }

    manifest.runs.forEach((r) => {
      const opt = document.createElement("option");
      opt.value = r.run_id;
      opt.textContent = `${r.run_id} (${r.niche_label})`;
      runSelect.appendChild(opt);
    });

    currentRunId = manifest.runs[0].run_id;
    if (manifest.runs[0].items?.length) {
      selectedSlug = manifest.runs[0].items[0].slug;
    }

    runSelect.addEventListener("change", (e) => {
      currentRunId = e.target.value;
      const run = getCurrentRun();
      selectedSlug = run?.items?.[0]?.slug || null;
      renderAll();
    });

    document.getElementById("statusFilter").addEventListener("change", renderAll);
    document.getElementById("exportCsvBtn").addEventListener("click", exportApprovedCsv);

    renderAll();
  }

  function getCurrentRun() {
    return manifest.runs.find((r) => r.run_id === currentRunId) || manifest.runs[0];
  }

  function renderAll() {
    const run = getCurrentRun();
    if (!run) return;
    renderKpis(run);
    renderProspectList(run);
    renderDetail(run);
  }

  function renderKpis(run) {
    const rate = manifest.usd_to_inr || 84;
    const items = run.items || [];
    const approved = items.filter((i) => ["approved", "sent", "replied"].includes(getItemStatus(i.slug, i.status)));
    const totalMrrUsd = items.reduce((sum, i) => sum + (i.audit?.recommended_retainer_usd || 0), 0);
    const approvedMrrUsd = approved.reduce((sum, i) => sum + (i.audit?.recommended_retainer_usd || 0), 0);

    document.getElementById("kpiStrip").innerHTML = `
      <div class="kpi-card">
        <div class="kpi-label">Scouted / Qualified</div>
        <div class="kpi-value">${run.scouted_count} / ${run.qualified_count}</div>
        <div class="kpi-sub">${escapeHtml(run.engine)}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Real Samples Built</div>
        <div class="kpi-value">${items.length}</div>
        <div class="kpi-sub">${escapeHtml(run.deliverable_type || "Interactive Sample + CSV / Brief")}</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Approved / Active</div>
        <div class="kpi-value">${approved.length} / ${items.length}</div>
        <div class="kpi-sub">Ready for outreach</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Batch Retainer Potential</div>
        <div class="kpi-value">$${totalMrrUsd.toLocaleString()}/mo</div>
        <div class="kpi-sub">${formatINR(totalMrrUsd, rate)}/mo (Approved: $${approvedMrrUsd.toLocaleString()})</div>
      </div>
    `;
  }

  function renderProspectList(run) {
    const filter = document.getElementById("statusFilter").value;
    const listEl = document.getElementById("prospectList");
    const items = (run.items || []).filter((item) => {
      const st = getItemStatus(item.slug, item.status);
      return filter === "all" || st === filter;
    });

    if (!items.length) {
      listEl.innerHTML = `<div class="empty-state">No prospects match this status filter.</div>`;
      return;
    }

    if (!items.some((i) => i.slug === selectedSlug)) {
      selectedSlug = items[0].slug;
    }

    listEl.innerHTML = items
      .map((item) => {
        const st = getItemStatus(item.slug, item.status);
        const activeClass = item.slug === selectedSlug ? "active" : "";
        return `
          <div class="prospect-card ${activeClass}" data-slug="${escapeHtml(item.slug)}">
            <div class="card-top">
              <div>
                <div class="company-title">${escapeHtml(item.prospect.company_name)}</div>
                <div class="company-meta">${escapeHtml(item.prospect.location)} · ${escapeHtml(item.prospect.country)}</div>
              </div>
              <span class="badge badge-score">${item.audit.icp_score}/100</span>
            </div>
            <div class="card-footer">
              <span>$${item.audit.recommended_retainer_usd.toLocaleString()}/mo</span>
              <span class="badge badge-${st}">${st}</span>
            </div>
          </div>
        `;
      })
      .join("");

    listEl.querySelectorAll(".prospect-card").forEach((card) => {
      card.addEventListener("click", () => {
        selectedSlug = card.dataset.slug;
        renderAll();
      });
    });
  }

  function renderDetail(run) {
    const pane = document.getElementById("detailPane");
    const item = (run.items || []).find((i) => i.slug === selectedSlug);
    if (!item) {
      pane.innerHTML = `<div class="empty-state">Select a prospect to inspect.</div>`;
      return;
    }

    const rate = manifest.usd_to_inr || 84;
    const p = item.prospect;
    const a = item.audit;
    const o = item.outreach;
    const st = getItemStatus(item.slug, item.status);

    const sampleUrl = item.files.sample_html || item.files.demo_html;
    const sampleLabel = item.files.sample_html ? "Live Sample Sheet" : "Live Micro-Demo";
    const csvBtn = item.files.leads_csv
      ? `<a class="btn btn-green" href="${escapeHtml(item.files.leads_csv)}" download>Download CSV ↓</a>`
      : "";
    const auditBtn = item.files.audit_html
      ? `<a class="btn" href="${escapeHtml(item.files.audit_html)}" target="_blank">Open Audit ↗</a>`
      : "";
    const auditTabBtn = item.files.audit_html
      ? `<button class="tab-btn ${activeTab === "audit" ? "active" : ""}" data-tab="audit">1-Page Brief</button>`
      : "";

    pane.innerHTML = `
      <div class="detail-header">
        <div>
          <h2>${escapeHtml(p.company_name)}</h2>
          <div class="company-meta">
            ${escapeHtml(p.location)}, ${escapeHtml(p.country)} ·
            <a class="link" href="${escapeHtml(p.website)}" target="_blank" rel="noopener">${escapeHtml(p.website)}</a>
          </div>
        </div>
        <div class="status-bar">
          <a class="btn btn-primary" href="${escapeHtml(sampleUrl)}" target="_blank">Open ${sampleLabel} ↗</a>
          ${csvBtn}
          ${auditBtn}
          <button class="btn ${st === "pending" ? "btn-amber" : ""}" data-set-status="pending">Pending</button>
          <button class="btn ${st === "approved" ? "btn-green" : ""}" data-set-status="approved">Approve ✓</button>
          <button class="btn ${st === "sent" ? "btn-primary" : ""}" data-set-status="sent">Sent</button>
          <button class="btn ${st === "replied" ? "btn-purple" : ""}" data-set-status="replied">Replied</button>
        </div>
      </div>

      <div class="tabs">
        <button class="tab-btn ${activeTab === "overview" ? "active" : ""}" data-tab="overview">Overview & Fit</button>
        <button class="tab-btn ${activeTab === "demo" ? "active" : ""}" data-tab="demo">${sampleLabel}</button>
        ${auditTabBtn}
        <button class="tab-btn ${activeTab === "outreach" ? "active" : ""}" data-tab="outreach">Outreach & Loom Script</button>
      </div>

      <div id="tabContent"></div>
    `;

    pane.querySelectorAll("[data-set-status]").forEach((btn) => {
      btn.addEventListener("click", () => setItemStatus(item.slug, btn.dataset.setStatus));
    });

    pane.querySelectorAll("[data-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.dataset.tab;
        renderDetail(run);
      });
    });

    const content = document.getElementById("tabContent");
    if (activeTab === "overview") {
      const e = item.enrichment || null;
      const intentHtml = e?.buying_intent_signals?.length
        ? `<div class="panel"><h3>Buying-Intent Signals & Live Tech</h3><ul>${e.buying_intent_signals.map((s) => `<li><strong>${escapeHtml(s.signal_type)}:</strong> ${escapeHtml(s.evidence)}</li>`).join("")}<li><strong>Detected Widgets:</strong> ${escapeHtml((e.existing_chat_or_booking_widgets || ["None"]).join(", "))}</li></ul></div>`
        : "";
      content.innerHTML = `
        <div class="grid-2">
          <div class="panel">
            <h3>Observed Website Gaps</h3>
            <ul>${p.observable_gaps.map((g) => `<li>${escapeHtml(g)}</li>`).join("")}</ul>
          </div>
          <div class="panel">
            <h3>Commercial & ROI Snapshot</h3>
            <ul>
              <li><strong>ICP Score:</strong> ${a.icp_score}/100 (Geo ${a.score_breakdown.geo_ticket_fit}/30 · Gap ${a.score_breakdown.automation_gap}/30 · Reach ${a.score_breakdown.reachability}/20 · Wow ${a.score_breakdown.demo_wow_factor}/20)</li>
              <li><strong>Est. Monthly Revenue Leak:</strong> $${a.estimated_monthly_leak_usd.toLocaleString()}/mo</li>
              <li><strong>Suggested Retainer:</strong> $${a.recommended_retainer_usd.toLocaleString()}/mo (${formatINR(a.recommended_retainer_usd, rate)}/mo)</li>
              <li><strong>Pilot Setup Fee:</strong> $${a.recommended_setup_fee_usd.toLocaleString()}</li>
              <li><strong>Contact:</strong> ${escapeHtml(p.contact_channels.email || p.contact_channels.contact_page || p.contact_channels.phone || "See website")}</li>
            </ul>
          </div>
        </div>
        <div class="grid-2" style="margin-top:14px;">
          <div class="panel">
            <h3>Micro-Demo Concept</h3>
            <p style="margin:0;font-size:13.5px;">${escapeHtml(a.micro_demo_concept)}</p>
          </div>
          <div class="panel">
            <h3>14-Day Build Scope</h3>
            <ul>${a.deliverable_scope_14_days.map((s) => `<li>${escapeHtml(s)}</li>`).join("")}</ul>
          </div>
        </div>
        ${intentHtml ? `<div style="margin-top:14px;">${intentHtml}</div>` : ""}
      `;
    } else if (activeTab === "demo") {
      content.innerHTML = `<iframe class="preview-frame" src="${escapeHtml(sampleUrl)}" title="${sampleLabel}"></iframe>`;
    } else if (activeTab === "audit" && item.files.audit_html) {
      content.innerHTML = `<iframe class="preview-frame" src="${escapeHtml(item.files.audit_html)}" title="1-Page ROI Audit"></iframe>`;
    } else if (activeTab === "outreach") {
      const e1Sub = getDraftOverride(item.slug, "e1_sub", o.email_1.subject);
      const e1Body = getDraftOverride(item.slug, "e1_body", o.email_1.body);
      const f1Sub = getDraftOverride(item.slug, "f1_sub", o.followup_1.subject);
      const f1Body = getDraftOverride(item.slug, "f1_body", o.followup_1.body);
      const f2Sub = getDraftOverride(item.slug, "f2_sub", o.followup_2.subject);
      const f2Body = getDraftOverride(item.slug, "f2_body", o.followup_2.body);
      const dm = getDraftOverride(item.slug, "dm", o.dm_short);
      const loom = getDraftOverride(item.slug, "loom", o.loom_script_60s);

      content.innerHTML = `
        <div class="outreach-block">
          <div class="outreach-header">
            <strong>Email 1 — Evidence + Custom Demo Hook</strong>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn" data-copy="e1_sub">Copy Subject</button>
              <button class="btn btn-primary" data-copy="e1_body">Copy Body</button>
            </div>
          </div>
          <label class="field-label">Subject</label>
          <input class="text-input" data-draft="e1_sub" value="${escapeHtml(e1Sub)}" />
          <label class="field-label">Body</label>
          <textarea class="textarea-input" data-draft="e1_body">${escapeHtml(e1Body)}</textarea>
        </div>

        <div class="outreach-block">
          <div class="outreach-header">
            <strong>Follow-up 1 (Day 3)</strong>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn" data-copy="f1_sub">Copy Subject</button>
              <button class="btn" data-copy="f1_body">Copy Body</button>
            </div>
          </div>
          <label class="field-label">Subject</label>
          <input class="text-input" data-draft="f1_sub" value="${escapeHtml(f1Sub)}" />
          <label class="field-label">Body</label>
          <textarea class="textarea-input" data-draft="f1_body">${escapeHtml(f1Body)}</textarea>
        </div>

        <div class="outreach-block">
          <div class="outreach-header">
            <strong>Follow-up 2 (Day 7 Breakup)</strong>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn" data-copy="f2_sub">Copy Subject</button>
              <button class="btn" data-copy="f2_body">Copy Body</button>
            </div>
          </div>
          <label class="field-label">Subject</label>
          <input class="text-input" data-draft="f2_sub" value="${escapeHtml(f2Sub)}" />
          <label class="field-label">Body</label>
          <textarea class="textarea-input" data-draft="f2_body">${escapeHtml(f2Body)}</textarea>
        </div>

        <div class="grid-2">
          <div class="outreach-block">
            <div class="outreach-header">
              <strong>LinkedIn / Contact Form DM</strong>
              <button class="btn" data-copy="dm">Copy DM</button>
            </div>
            <textarea class="textarea-input" data-draft="dm">${escapeHtml(dm)}</textarea>
          </div>
          <div class="outreach-block">
            <div class="outreach-header">
              <strong>60-Second Loom Recording Script</strong>
              <button class="btn" data-copy="loom">Copy Script</button>
            </div>
            <textarea class="textarea-input" data-draft="loom">${escapeHtml(loom)}</textarea>
          </div>
        </div>
      `;

      content.querySelectorAll("[data-draft]").forEach((el) => {
        el.addEventListener("input", () => setDraftOverride(item.slug, el.dataset.draft, el.value));
      });

      content.querySelectorAll("[data-copy]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const kind = btn.dataset.copy;
          let text = "";
          if (kind === "e1_sub") {
            text = getDraftOverride(item.slug, "e1_sub", o.email_1.subject);
          } else if (kind === "e1_body") {
            text = getDraftOverride(item.slug, "e1_body", o.email_1.body);
          } else if (kind === "f1_sub") {
            text = getDraftOverride(item.slug, "f1_sub", o.followup_1.subject);
          } else if (kind === "f1_body") {
            text = getDraftOverride(item.slug, "f1_body", o.followup_1.body);
          } else if (kind === "f2_sub") {
            text = getDraftOverride(item.slug, "f2_sub", o.followup_2.subject);
          } else if (kind === "f2_body") {
            text = getDraftOverride(item.slug, "f2_body", o.followup_2.body);
          } else if (kind === "dm") {
            text = getDraftOverride(item.slug, "dm", o.dm_short);
          } else if (kind === "loom") {
            text = getDraftOverride(item.slug, "loom", o.loom_script_60s);
          }
          navigator.clipboard.writeText(text).then(() => showToast("Copied to clipboard!"));
        });
      });
    }
  }

  function exportApprovedCsv() {
    const run = getCurrentRun();
    if (!run) return;
    const approved = (run.items || []).filter((i) => getItemStatus(i.slug, i.status) === "approved");
    if (!approved.length) {
      showToast("No Approved leads yet — click Approve ✓ on a prospect first.");
      return;
    }

    const headers = [
      "company_name", "location", "country", "website", "contact_email",
      "contact_page", "icp_score", "retainer_usd", "email_1_subject", "email_1_body", "dm_short"
    ];

    const csvEscape = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = [headers.join(",")];

    approved.forEach((item) => {
      const p = item.prospect;
      const a = item.audit;
      const o = item.outreach;
      rows.push([
        p.company_name,
        p.location,
        p.country,
        p.website,
        p.contact_channels.email || "",
        p.contact_channels.contact_page || "",
        a.icp_score,
        a.recommended_retainer_usd,
        getDraftOverride(item.slug, "e1_sub", o.email_1.subject),
        getDraftOverride(item.slug, "e1_body", o.email_1.body),
        getDraftOverride(item.slug, "dm", o.dm_short),
      ].map(csvEscape).join(","));
    });

    const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${run.run_id}-approved-outreach.csv`;
    link.click();
    URL.revokeObjectURL(url);
    showToast(`Exported ${approved.length} approved lead(s) to CSV!`);
  }

  init();
})();
