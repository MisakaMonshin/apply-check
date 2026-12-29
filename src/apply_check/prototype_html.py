"""Offline HTML prototype, 3-way evaluation, and SQL funnel renderer."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from .funnel_sql import FUNNEL_SQL_QUERY


def _safe_json_for_script(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def render_html(bundle: dict[str, Any], evaluation: dict[str, Any], funnel: dict[str, Any]) -> str:
    """Render offline single-page HTML for apply-check."""
    payload = {
        "jds": bundle["jds"],
        "candidates": bundle["candidates"]["candidates"],
        "evaluation": evaluation,
        "funnel": funnel,
        "funnel_sql": FUNNEL_SQL_QUERY,
    }
    embedded_json = _safe_json_for_script(payload)
    banner_text = html.escape(
        "全部为合成数据与模拟预测，仅用于产品、测试及数据分析演示，不代表真实招聘结论或模型表现。"
    )
    title = "apply-check · 校招志愿核对助手"
    description = "用合成岗位数据对比「优先」与「必须」，高亮原文证据，模拟撤回后的可用名额，查看三路离线评测和 SQL 投递漏斗。"
    sql_escaped = html.escape(FUNNEL_SQL_QUERY)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<meta name="description" content="{description}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{description}">
<meta property="og:type" content="website">
<meta property="og:url" content="https://misakamonshin.github.io/apply-check/">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg%20xmlns='http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg'%20viewBox='0%200%2032%2032'%3E%3Crect%20width='32'%20height='32'%20rx='7'%20fill='%233730a3'/%3E%3Cpath%20d='M8%2016l5%205L24%2010'%20stroke='white'%20stroke-width='4'%20stroke-linecap='round'%20stroke-linejoin='round'%20fill='none'/%3E%3C/svg%3E">
<link rel="stylesheet" href="./tokens.css">
<style>
  .wrap {{ max-width: 1200px; margin: 0 auto; padding: var(--space-4) var(--space-5) 48px; overflow-wrap: anywhere; }}
  #synthetic-banner {{
    background: var(--warn-bg);
    border: 1px solid var(--warn-bd);
    color: #92400e;
    padding: 10px 14px;
    border-radius: var(--radius-md);
    font-weight: 600;
    font-size: 13px;
    margin-bottom: 14px;
  }}
  header {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 14px;
  }}
  header h1 {{ margin: 0; font-size: 22px; }}
  header p {{ margin: 2px 0 0; font-size: 13px; color: var(--muted); }}
  .btn {{
    color: var(--text);
    padding: 6px 12px;
    font-size: 13px;
    cursor: pointer;
    font-weight: 500;
  }}
  .btn:hover {{ background: var(--surface-subtle); }}
  .btn.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .btn-sm {{ padding: 3px 8px; font-size: 12px; }}
  .tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 10px;
    margin-bottom: 18px;
  }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
  .grid-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }}
  @media (max-width: 860px) {{
    .grid-2, .grid-3 {{ grid-template-columns: minmax(0, 1fr); }}
  }}
  .card {{
    padding: 14px 16px;
    margin-bottom: 14px;
  }}
  .card h2, .card h3 {{ margin: 0 0 8px; font-size: 16px; }}
  .muted {{ color: var(--muted); font-size: 12.5px; }}
  .badge-tag {{ background: var(--surface-subtle); color: #334155; border-color: #cbd5e1; font-weight: 500; }}
  .badge-pref {{ background: #fef3c7; color: #92400e; border-color: #fcd34d; }}
  .badge-type-hard {{ background: #fee2e2; color: #991b1b; border-color: #fca5a5; }}
  .badge-type-bonus {{ background: #e0f2fe; color: #075985; border-color: #7dd3fc; }}
  .badge-type-quota {{ background: var(--surface-subtle); color: var(--muted); border-color: #cbd5e1; }}
  .ctrl-row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 6px 0; }}
  .ctrl-label {{ min-width: 150px; font-size: 13px; font-weight: 600; }}
  .req-row {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 6px 8px;
    border: 1px solid var(--border);
    border-radius: var(--radius-sm);
    margin-top: 6px;
    background: #fcfdff;
  }}
  .req-row button.quote-btn {{
    text-align: left;
    border: none;
    background: transparent;
    color: var(--accent);
    cursor: pointer;
    font-size: 13px;
    padding: 0;
    text-decoration: underline;
  }}
  #quote-viewer {{
    background: var(--bg);
    border: 1px dashed #94a3b8;
    border-radius: var(--radius-md);
    padding: 12px;
    font-size: 14px;
    min-height: 68px;
  }}
  #quote-viewer mark {{
    background: #fef08a;
    color: var(--text);
    padding: 1px 3px;
    border-radius: 3px;
    font-weight: 600;
  }}
  .split-box {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    justify-content: space-between;
    align-items: center;
    border-top: 1px solid var(--border);
    margin-top: 10px;
    padding-top: 8px;
    font-size: 12.5px;
  }}
  .warning-box {{
    background: var(--warn-bg);
    border: 1px solid var(--warn-bd);
    color: #92400e;
    padding: 8px 10px;
    border-radius: var(--radius-sm);
    font-size: 13px;
    font-weight: 600;
    margin-top: 8px;
  }}
  .table-scroll {{ overflow-x: auto; overflow-wrap: normal; }}
  .table-scroll th {{ white-space: nowrap; }}
  .kpi {{ background: var(--bg); border: 1px solid var(--border); border-radius: var(--radius-md); padding: 10px 12px; }}
  .kpi .val {{ font-size: 20px; font-weight: 700; margin-top: 2px; }}
  .funnel-row {{ display: flex; align-items: center; gap: 10px; margin: 7px 0; }}
  .funnel-label {{ width: 140px; font-size: 13px; font-weight: 600; }}
  .funnel-track {{ flex: 1; background: var(--border); border-radius: var(--radius-sm); height: 22px; overflow: hidden; }}
  .funnel-bar {{ height: 100%; background: var(--accent); display: flex; align-items: center; padding-left: 8px; color: #fff; font-size: 12px; font-weight: 600; min-width: 36px; }}
  .funnel-bar.optional {{ background: #0284c7; }}
  pre.sql-box {{
    background: var(--text);
    color: var(--border);
    padding: 12px;
    border-radius: var(--radius-md);
    overflow-x: auto;
    font-size: 12px;
    line-height: 1.5;
  }}
  .log-list {{ max-height: 160px; overflow-y: auto; font-size: 12.5px; }}
  .log-item {{ border-bottom: 1px solid var(--border); padding: 4px 0; }}
  .gate-ok {{ color: var(--ok); font-weight: 700; }}
  .gate-bad {{ color: var(--bad); font-weight: 700; }}
  details {{ padding: 6px 10px; margin-top: var(--space-2); }}
  summary {{ cursor: pointer; font-weight: 600; font-size: 13px; }}
  @media (max-width: 480px) {{
    .wrap {{ padding-inline: var(--space-3); }}
    .card {{ padding: var(--space-3); }}
    .badge-pref {{ max-width: 100%; white-space: normal; }}
    .req-row > div, .quote-btn, select {{ max-width: 100%; }}
    .quote-btn {{ overflow-wrap: anywhere; }}
    .tabs .btn:first-child {{ flex-basis: 100%; }}
    .tabs .btn {{ flex: 1 1 auto; }}
    #fact-controls .ctrl-label {{ flex-basis: 100%; }}
    #fact-controls .ctrl-row {{ margin-bottom: var(--space-3); }}
  }}
</style>
</head>
<body>
<a class="skip-link" href="#main-content">跳至主内容</a>
<div class="wrap">
  <div id="synthetic-banner">{banner_text}</div>
  <header>
    <div>
      <h1>{title}</h1>
      <p>原文证据高亮 · 个人偏好与企业资格隔离 · 保守名额区间 · 三路离线评测 · SQLite 投递漏斗</p>
    </div>
    <button id="reset-demo" class="btn" type="button">重置演示状态</button>
  </header>

  <nav class="tabs" role="tablist" aria-label="功能分区">
    <button class="btn active" role="tab" aria-selected="true" aria-controls="tab-workbench" data-tab="tab-workbench" type="button">30秒演示 &amp; 核对工作台</button>
    <button class="btn" role="tab" aria-selected="false" aria-controls="tab-evaluation" data-tab="tab-evaluation" type="button">三路方案离线评测</button>
    <button class="btn" role="tab" aria-selected="false" aria-controls="tab-funnel" data-tab="tab-funnel" type="button">SQL 投递漏斗专题</button>
  </nav>

  <main id="main-content" tabindex="-1">
  <section id="tab-workbench" class="tab-panel active" role="tabpanel">
    <div class="card">
      <h2>30 秒对比：「优先」vs「必须」（Hero Demo）</h2>
      <p class="muted">默认「有相关实习经历」为 <strong>无 (false)</strong>：左侧加分项仍符合，右侧硬条件不符合；切换为 <strong>未填写 (unknown)</strong> 后右侧变为「? 待补充」且绝不剔除。</p>
      <div id="hero-demo" class="grid-2"></div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>1. 候选人事实（三态切换实时重算）</h3>
        <div id="fact-controls"></div>
      </div>
      <div class="card">
        <h3>2. 个人偏好降权（与企业资格隔离）</h3>
        <p class="muted">降权标签仅改变排序分数与偏好说明，企业标签、条目类型与资格判定保持逐值不变。</p>
        <div id="preference-controls"></div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>3. 原文引用定位（#quote-viewer）</h3>
        <div id="quote-viewer">点击任意岗位下的要求文本，在此精确高亮原文片段。</div>
      </div>
      <div class="card">
        <h3>4. 行内纠错覆盖日志（#override-log）</h3>
        <div id="override-log" class="log-list"><div class="muted">暂无纠错记录。点击任意非批次要求旁的「纠错」按钮可在硬条件 / 加分项间切换。</div></div>
      </div>
    </div>

    <div class="card">
      <h3>5. 批次名额模拟器（#quota-simulator）</h3>
      <div id="quota-simulator"></div>
    </div>

    <div class="card">
      <h3>6. 岗位核对列表（#job-list · 企业资格与个人偏好分区）</h3>
      <p class="muted">展示 Hero 两条示例 + 前 6 条评测岗位。待补充岗位绝不隐藏。</p>
      <div id="job-list"></div>
    </div>
  </section>

  <section id="tab-evaluation" class="tab-panel" role="tabpanel">
    <div class="card">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;">
        <h2>三路方案离线评测（rule_only vs llm_only vs llm_plus_rule）</h2>
        <div class="ctrl-row" id="split-toggle">
          <button class="btn btn-sm active" data-split="holdout" type="button">holdout（冻结验收集）</button>
          <button class="btn btn-sm" data-split="dev" type="button">dev（调参开发集）</button>
        </div>
      </div>
      <p class="muted">数据来源：<code>synthetic_fixture</code>（人工构造离线预测快照）。<code>median_review_seconds_proxy</code> 为合成代理值，不代表真实节时收益。</p>
      <div id="evaluation-table"></div>
    </div>
  </section>

  <section id="tab-funnel" class="tab-panel" role="tabpanel">
    <div class="card">
      <h2>SQL 投递漏斗专题（SQLite 内存窗口去重）</h2>
      <div id="funnel-report"></div>
    </div>
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
        <h3>可复核 SQL 查询（CTE + ROW_NUMBER）</h3>
        <button id="copy-sql" class="btn btn-sm" type="button">复制 SQL</button>
      </div>
      <pre class="sql-box" id="sql-text">{sql_escaped}</pre>
    </div>
  </section>
  </main>
</div>

<script id="app-data" type="application/json">{embedded_json}</script>
<script>
(function() {{
  const DATA = JSON.parse(document.getElementById("app-data").textContent);
  const DEFAULT_CAND = DATA.candidates[0];
  const FACT_LABELS = {{
    related_internship: "有相关实习经历",
    grad_2027: "2027 届应届毕业",
    python_sql: "熟练 SQL / Python",
    automation_qa: "自动化测试经验",
    english_cet6: "英语六级通过",
    stats_abtest: "AB 实验与指标分析"
  }};
  const STATE_LABELS = {{ true: "有", false: "无", unknown: "未填写" }};
  const ELIG_META = {{
    eligible: {{ text: "✓ 符合", cls: "badge-eligible" }},
    ineligible: {{ text: "✗ 不符合", cls: "badge-ineligible" }},
    pending_info: {{ text: "? 待补充", cls: "badge-pending_info" }},
    needs_verification: {{ text: "⚠ 待核实", cls: "badge-needs_verification" }}
  }};
  const TYPE_META = {{
    hard_requirement: {{ text: "硬条件", cls: "badge-type-hard" }},
    preference_bonus: {{ text: "加分项", cls: "badge-type-bonus" }},
    batch_quota_rule: {{ text: "批次规则", cls: "badge-type-quota" }}
  }};
  const VERDICT_TEXT = {{
    met: "✓ 满足",
    failed_hard: "✗ 不满足",
    needs_info: "? 待补充",
    bonus_met: "★ 加分满足",
    bonus_unfilled: "○ 未满足（不剔除）",
    bonus_missing: "○ 未填写（不剔除）",
    quota_recorded: "ⓘ 已记录批次规则",
    needs_verification: "⚠ 待核实"
  }};
  const UNKNOWN_WARN = "撤回能否恢复名额原文未写清，请核实该批次规则";
  const PREF_TAGS = ["加班多", "出差多", "早班", "一线城市"];

  const SIM_DEFAULT_APPS = [
    {{ id: "sim_1", label: "志愿 1｜校招正式岗 A", job_kind: "campus", status: "submitted" }},
    {{ id: "sim_2", label: "志愿 2｜校招正式岗 B", job_kind: "campus", status: "withdrawn" }},
    {{ id: "sim_3", label: "志愿 3｜校招正式岗 C", job_kind: "campus", status: "saved" }},
    {{ id: "sim_4", label: "志愿 4｜暑期实习岗 D", job_kind: "intern", status: "submitted" }}
  ];

  let state = {{}};
  function resetState() {{
    state = {{
      facts: Object.assign({{}}, DEFAULT_CAND.facts),
      deprioritize_tags: DEFAULT_CAND.deprioritize_tags.slice(),
      overrides: {{}},
      overrideLog: [],
      overrideSeq: 1,
      activeSplit: "holdout",
      sim: {{
        max_slots: 2,
        intern_separate: true,
        withdraw_restores_slot: "unknown",
        target_kind: "campus",
        apps: SIM_DEFAULT_APPS.map(a => Object.assign({{}}, a))
      }}
    }};
    const qv = document.getElementById("quote-viewer");
    if (qv) qv.textContent = "点击任意岗位下的要求文本，在此精确高亮原文片段。";
  }}

  function esc(s) {{
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }}

  function fmtRate(r) {{
    if (!r || r.rate === null || r.rate === undefined) return "— (" + (r ? r.num + "/" + r.den : "0/0") + ")";
    return (r.rate * 100).toFixed(1) + "% (" + r.num + "/" + r.den + ")";
  }}

  function validateQuote(rawText, req) {{
    if (!req.quote_text || req.quote_start === null || req.quote_end === null) {{
      return {{ valid: false, reason: "missing_quote" }};
    }}
    if (!Number.isInteger(req.quote_start) || !Number.isInteger(req.quote_end)) {{
      return {{ valid: false, reason: "invalid_span" }};
    }}
    if (req.quote_start < 0 || req.quote_end <= req.quote_start || req.quote_end > rawText.length) {{
      return {{ valid: false, reason: "invalid_span" }};
    }}
    if (rawText.slice(req.quote_start, req.quote_end) !== req.quote_text) {{
      return {{ valid: false, reason: "text_mismatch" }};
    }}
    return {{ valid: true, reason: "valid" }};
  }}

  function effectiveReqType(jdId, req) {{
    const key = jdId + "::" + req.req_id;
    return state.overrides[key] || req.req_type;
  }}

  function evalJob(jd) {{
    const verdicts = jd.gold_requirements.map(req => {{
      const rtype = effectiveReqType(jd.jd_id, req);
      const q = validateQuote(jd.raw_text, req);
      if (!q.valid) {{
        return {{ req, rtype, verdict: "needs_verification", quote_valid: false, reason: q.reason }};
      }}
      if (rtype === "batch_quota_rule") {{
        return {{ req, rtype, verdict: "quota_recorded", quote_valid: true, reason: "valid" }};
      }}
      const fv = state.facts[req.fact_key] || "unknown";
      if (rtype === "preference_bonus") {{
        const v = fv === "true" ? "bonus_met" : (fv === "false" ? "bonus_unfilled" : "bonus_missing");
        return {{ req, rtype, verdict: v, quote_valid: true, reason: "valid" }};
      }}
      const v = fv === "true" ? "met" : (fv === "false" ? "failed_hard" : "needs_info");
      return {{ req, rtype, verdict: v, quote_valid: true, reason: "valid" }};
    }});
    let elig = "eligible";
    if (verdicts.some(v => !v.quote_valid)) elig = "needs_verification";
    else if (verdicts.some(v => v.verdict === "failed_hard")) elig = "ineligible";
    else if (verdicts.some(v => v.verdict === "needs_info")) elig = "pending_info";

    const hits = Array.from(new Set(jd.tags.filter(t => state.deprioritize_tags.includes(t)))).sort();
    const score = Math.max(0, 100 - 10 * hits.length);
    const note = hits.length ? "已按个人偏好降权：" + hits.join("、") : "未命中降权标签";
    return {{ jd, elig, verdicts, score, note, hits }};
  }}

  function showQuote(jd, req) {{
    const qv = document.getElementById("quote-viewer");
    const q = validateQuote(jd.raw_text, req);
    if (!q.valid) {{
      qv.innerHTML = "<span class='badge badge-needs_verification'>⚠ 待核实</span> 无效引用（原因：" + esc(q.reason) + "）。原文：" + esc(jd.raw_text);
      return;
    }}
    const pre = esc(jd.raw_text.slice(0, req.quote_start));
    const mid = esc(jd.raw_text.slice(req.quote_start, req.quote_end));
    const post = esc(jd.raw_text.slice(req.quote_end));
    qv.innerHTML = "<div class='muted' style='margin-bottom:4px;'>来源：" + esc(jd.title) + "（[" + req.quote_start + ", " + req.quote_end + ")）</div>" + pre + "<mark>" + mid + "</mark>" + post;
  }}

  function toggleOverride(jd, req) {{
    const key = jd.jd_id + "::" + req.req_id;
    const before = effectiveReqType(jd.jd_id, req);
    if (before === "batch_quota_rule") return;
    const after = before === "hard_requirement" ? "preference_bonus" : "hard_requirement";
    state.overrides[key] = after;
    state.overrideLog.push({{
      sequence: state.overrideSeq++,
      jd_id: jd.jd_id,
      req_id: req.req_id,
      before,
      after
    }});
    renderWorkbench();
  }}

  function renderHero() {{
    const box = document.getElementById("hero-demo");
    box.innerHTML = DATA.jds.hero_demo.map(jd => {{
      const ev = evalJob(jd);
      const em = ELIG_META[ev.elig];
      const target = ev.verdicts.find(v => v.req.fact_key === "related_internship");
      const tm = TYPE_META[target.rtype];
      return (
        "<div class='card' style='margin-bottom:0;' data-hero-jd='" + esc(jd.jd_id) + "'>" +
        "<div style='display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;'>" +
        "<strong>" + esc(jd.title) + "</strong>" +
        "<span class='badge " + em.cls + "'>" + em.text + "</span>" +
        "</div>" +
        "<div style='font-size:14px;background:var(--bg);padding:8px 10px;border-radius:var(--radius-sm);margin-bottom:6px;'>" +
        "原文关键句：<strong>「" + esc(target.req.quote_text) + "」</strong>" +
        "</div>" +
        "<div class='muted'>条款分类：<span class='badge " + tm.cls + "'>" + tm.text + "</span> · 条目判定：" + esc(VERDICT_TEXT[target.verdict]) + "</div>" +
        "</div>"
      );
    }}).join("");
  }}

  function renderFactControls() {{
    const box = document.getElementById("fact-controls");
    const keys = Object.keys(state.facts);
    box.innerHTML = keys.map(k => {{
      const btns = ["true", "false", "unknown"].map(val =>
        "<button type='button' class='btn btn-sm " + (state.facts[k] === val ? "active" : "") + "' data-fact-key='" + esc(k) + "' data-fact-val='" + val + "'>" + STATE_LABELS[val] + "</button>"
      ).join("");
      return "<div class='ctrl-row'><span class='ctrl-label'>" + esc(FACT_LABELS[k] || k) + "</span>" + btns + "</div>";
    }}).join("");
    box.querySelectorAll("button[data-fact-key]").forEach(btn => {{
      btn.addEventListener("click", () => {{
        state.facts[btn.dataset.factKey] = btn.dataset.factVal;
        renderWorkbench();
      }});
    }});
  }}

  function renderPrefControls() {{
    const box = document.getElementById("preference-controls");
    box.innerHTML = "<div class='ctrl-row'>" + PREF_TAGS.map(tag => {{
      const active = state.deprioritize_tags.includes(tag);
      return "<button type='button' class='btn btn-sm " + (active ? "active" : "") + "' data-pref-tag='" + esc(tag) + "'>" + (active ? "✓ 已降权：" : "+ 降权：") + esc(tag) + "</button>";
    }}).join("") + "</div>";
    box.querySelectorAll("button[data-pref-tag]").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const tag = btn.dataset.prefTag;
        const idx = state.deprioritize_tags.indexOf(tag);
        if (idx >= 0) state.deprioritize_tags.splice(idx, 1);
        else state.deprioritize_tags.push(tag);
        renderWorkbench();
      }});
    }});
  }}

  function renderOverrideLog() {{
    const box = document.getElementById("override-log");
    if (!state.overrideLog.length) {{
      box.innerHTML = "<div class='muted'>暂无纠错记录。点击任意非批次要求旁的「纠错」按钮可在硬条件 / 加分项间切换。</div>";
      return;
    }}
    box.innerHTML = state.overrideLog.map(item =>
      "<div class='log-item'>#" + item.sequence + " · <code>" + esc(item.jd_id) + "</code> / <code>" + esc(item.req_id) + "</code>：" +
      esc(item.before) + " → <strong>" + esc(item.after) + "</strong></div>"
    ).join("");
  }}

  function renderQuotaSimulator() {{
    const sim = state.sim;
    const filtered = sim.apps.filter(a => !sim.intern_separate || a.job_kind === sim.target_kind);
    const S = filtered.filter(a => a.status === "submitted").length;
    const W = filtered.filter(a => a.status === "withdrawn").length;
    let minR, maxR, warn = "";
    if (sim.withdraw_restores_slot === "yes") {{
      minR = maxR = Math.max(0, sim.max_slots - S);
    }} else if (sim.withdraw_restores_slot === "no") {{
      minR = maxR = Math.max(0, sim.max_slots - S - W);
    }} else {{
      minR = Math.max(0, sim.max_slots - S - W);
      maxR = Math.max(0, sim.max_slots - S);
      warn = UNKNOWN_WARN;
    }}
    const box = document.getElementById("quota-simulator");
    box.innerHTML =
      "<div class='ctrl-row'>" +
      "<label class='muted'>名额上限 M：<select id='sim-max'>" + [1,2,3,4,5].map(n => "<option value='" + n + "'" + (sim.max_slots===n?" selected":"") + ">" + n + "</option>").join("") + "</select></label>" +
      "<label class='muted'><input type='checkbox' id='sim-sep'" + (sim.intern_separate?" checked":"") + "> 实习单独计算</label>" +
      "<label class='muted'>目标类型：<select id='sim-kind'><option value='campus'" + (sim.target_kind==="campus"?" selected":"") + ">校招 campus</option><option value='intern'" + (sim.target_kind==="intern"?" selected":"") + ">实习 intern</option></select></label>" +
      "<label class='muted'>撤回规则：<select id='sim-wr'>" +
      "<option value='unknown'" + (sim.withdraw_restores_slot==="unknown"?" selected":"") + ">unknown（原文未写清）</option>" +
      "<option value='yes'" + (sim.withdraw_restores_slot==="yes"?" selected":"") + ">yes（可恢复）</option>" +
      "<option value='no'" + (sim.withdraw_restores_slot==="no"?" selected":"") + ">no（不恢复）</option>" +
      "</select></label>" +
      "</div>" +
      "<div class='grid-2' style='margin-top:8px;'>" +
      "<div>" + sim.apps.map(a =>
        "<div class='req-row'><span>" + esc(a.label) + " <span class='badge badge-tag'>" + esc(a.job_kind) + "</span></span>" +
        "<select data-app-id='" + esc(a.id) + "'>" +
        "<option value='saved'" + (a.status==="saved"?" selected":"") + ">saved 已保存</option>" +
        "<option value='submitted'" + (a.status==="submitted"?" selected":"") + ">submitted 已提交</option>" +
        "<option value='withdrawn'" + (a.status==="withdrawn"?" selected":"") + ">withdrawn 已撤回</option>" +
        "</select></div>"
      ).join("") + "</div>" +
      "<div class='kpi'><div class='muted'>当前计入目标池：已提交 S=" + S + "，已撤回 W=" + W + "（已保存占用恒为 0）</div>" +
      "<div class='val'>剩余名额区间：[" + minR + ", " + maxR + "]</div>" +
      (warn ? "<div class='warning-box'>⚠ " + esc(warn) + "</div>" : "<div class='muted' style='margin-top:6px;'>撤回规则已明确，区间收敛为确定单值。</div>") +
      "</div></div>";
    document.getElementById("sim-max").addEventListener("change", e => {{ sim.max_slots = Number(e.target.value); renderQuotaSimulator(); }});
    document.getElementById("sim-sep").addEventListener("change", e => {{ sim.intern_separate = e.target.checked; renderQuotaSimulator(); }});
    document.getElementById("sim-kind").addEventListener("change", e => {{ sim.target_kind = e.target.value; renderQuotaSimulator(); }});
    document.getElementById("sim-wr").addEventListener("change", e => {{ sim.withdraw_restores_slot = e.target.value; renderQuotaSimulator(); }});
    box.querySelectorAll("select[data-app-id]").forEach(sel => {{
      sel.addEventListener("change", e => {{
        const a = sim.apps.find(x => x.id === sel.dataset.appId);
        if (a) a.status = e.target.value;
        renderQuotaSimulator();
      }});
    }});
  }}

  function renderJobList() {{
    const jobs = DATA.jds.hero_demo.concat(DATA.jds.evaluation.slice(0, 6));
    const evaluated = jobs.map(evalJob).sort((a, b) => (b.score - a.score) || a.jd.jd_id.localeCompare(b.jd.jd_id));
    const box = document.getElementById("job-list");
    box.innerHTML = evaluated.map(ev => {{
      const em = ELIG_META[ev.elig];
      const tagsHtml = ev.jd.tags.map(t => "<span class='badge badge-tag'>" + esc(t) + "</span>").join(" ");
      const reqsHtml = ev.verdicts.map(v => {{
        const tm = TYPE_META[v.rtype];
        const fixBtn = v.rtype === "batch_quota_rule" ? "" :
          "<button type='button' class='btn btn-sm' data-override-jd='" + esc(ev.jd.jd_id) + "' data-override-req='" + esc(v.req.req_id) + "'>纠错</button>";
        return (
          "<div class='req-row'>" +
          "<div><span class='badge " + tm.cls + "'>" + tm.text + "</span> " +
          "<button type='button' class='quote-btn' data-jd-id='" + esc(ev.jd.jd_id) + "' data-req-id='" + esc(v.req.req_id) + "'>" + esc(v.req.quote_text || "（缺失引用）") + "</button></div>" +
          "<div style='display:flex;align-items:center;gap:6px;'><span class='muted'>" + esc(VERDICT_TEXT[v.verdict]) + "</span>" + fixBtn + "</div>" +
          "</div>"
        );
      }}).join("");
      return (
        "<div class='card' data-jd-id='" + esc(ev.jd.jd_id) + "'>" +
        "<div style='display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;'>" +
        "<div><strong>" + esc(ev.jd.title) + "</strong> <span class='muted'>(" + esc(ev.jd.jd_id) + " · " + esc(ev.jd.job_kind) + ")</span></div>" +
        "<div>企业资格：<span class='badge " + em.cls + "'>" + em.text + "</span></div>" +
        "</div>" +
        reqsHtml +
        "<div class='split-box'>" +
        "<div>岗位标签：" + tagsHtml + "</div>" +
        "<div>个人排序分：<strong>" + ev.score + "</strong> · <span class='" + (ev.hits.length ? "badge badge-pref" : "muted") + "'>" + esc(ev.note) + "</span></div>" +
        "</div></div>"
      );
    }}).join("");

    const jdMap = {{}};
    jobs.forEach(j => {{ jdMap[j.jd_id] = j; }});
    box.querySelectorAll("button.quote-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const jd = jdMap[btn.dataset.jdId];
        const req = jd.gold_requirements.find(r => r.req_id === btn.dataset.reqId);
        if (jd && req) showQuote(jd, req);
      }});
    }});
    box.querySelectorAll("button[data-override-jd]").forEach(btn => {{
      btn.addEventListener("click", () => {{
        const jd = jdMap[btn.dataset.overrideJd];
        const req = jd.gold_requirements.find(r => r.req_id === btn.dataset.overrideReq);
        if (jd && req) toggleOverride(jd, req);
      }});
    }});
  }}

  function renderWorkbench() {{
    renderHero();
    renderFactControls();
    renderPrefControls();
    renderOverrideLog();
    renderQuotaSimulator();
    renderJobList();
  }}

  function renderEvaluation() {{
    const split = state.activeSplit;
    const spData = DATA.evaluation[split];
    const pids = ["rule_only", "llm_only", "llm_plus_rule"];
    const box = document.getElementById("evaluation-table");
    let html = "<div class='table-scroll'><table><thead><tr><th>指标</th><th>发布门槛</th><th>rule_only</th><th>llm_only</th><th>llm_plus_rule</th></tr></thead><tbody>";
    const rows = [
      ["样本数", "—", p => p.sample_count],
      ["误剔除率 false_exclusion_rate", "== 0", p => fmtRate(p.metrics.false_exclusion_rate)],
      ["硬条件漏检数 missed_hard_req_count", "== 0", p => p.metrics.missed_hard_req_count],
      ["待核实率 needs_verification_rate", "<= 25.0%", p => fmtRate(p.metrics.needs_verification_rate)],
      ["引用有效率 quote_grounding_rate", "== 100.0%", p => fmtRate(p.metrics.quote_grounding_rate)],
      ["名额准确率 quota_accuracy_rate", "== 100.0%", p => fmtRate(p.metrics.quota_accuracy_rate)],
      ["复核耗时中位数（合成代理值）", "仅展示", p => p.metrics.median_review_seconds_proxy === null ? "—" : p.metrics.median_review_seconds_proxy.toFixed(1) + " s"],
      ["门槛结论 gate_passed", "五项全过", p => p.gate_passed ? "<span class='gate-ok'>✓ GATE PASSED</span>" : "<span class='gate-bad'>✗ GATE CLOSED</span>"]
    ];
    rows.forEach(([label, gate, fn]) => {{
      html += "<tr><td><strong>" + esc(label) + "</strong></td><td>" + esc(gate) + "</td>" +
        pids.map(pid => "<td>" + (label.includes("gate_passed") ? fn(spData[pid]) : esc(fn(spData[pid]))) + "</td>").join("") +
        "</tr>";
    }});
    html += "</tbody></table></div>";
    pids.forEach(pid => {{
      const fails = spData[pid].failures;
      html += "<details><summary>" + esc(pid) + " 失败明细（" + fails.length + " 条）</summary>";
      if (!fails.length) html += "<div class='muted' style='margin-top:6px;'>无失败记录。</div>";
      else {{
        html += "<div class='table-scroll'><table><thead><tr><th>jd_id</th><th>candidate_id</th><th>指标</th><th>原因</th></tr></thead><tbody>" +
          fails.map(f => "<tr><td>" + esc(f.jd_id) + "</td><td>" + esc(f.candidate_id) + "</td><td>" + esc(f.metric) + "</td><td>" + esc(f.reason) + "</td></tr>").join("") +
          "</tbody></table></div>";
      }}
      html += "</details>";
    }});
    box.innerHTML = html;
  }}

  function renderFunnel() {{
    const f = DATA.funnel;
    const o = f.overall;
    const base = Math.max(1, o.view_count);
    const bar = (label, count, opt) =>
      "<div class='funnel-row'><div class='funnel-label'>" + esc(label) + "</div>" +
      "<div class='funnel-track'><div class='funnel-bar" + (opt?" optional":"") + "' style='width:" + Math.max(5, Math.round(count / base * 100)) + "%'>" + count + "</div></div></div>";
    const groupTable = (title, obj) =>
      "<h3 style='margin-top:16px;'>" + esc(title) + "</h3><div class='table-scroll'><table><thead><tr><th>维度</th><th>浏览</th><th>核对</th><th>收藏（可选）</th><th>提交</th><th>核对→提交率</th><th>浏览→核对流失</th><th>成熟提交</th><th>7日推进率</th><th>乱序异常</th></tr></thead><tbody>" +
      Object.entries(obj).map(([k, s]) =>
        "<tr><td><strong>" + esc(k) + "</strong></td><td>" + s.view_count + "</td><td>" + s.check_count + "</td><td>" + s.save_count + "</td><td>" + s.submit_count + "</td><td>" + esc(fmtRate(s.check_to_submit_rate)) + "</td><td>" + s.view_to_check_drop_count + "</td><td>" + s.mature_submit_count + "</td><td>" + esc(fmtRate(s["7d_advance_rate"])) + "</td><td>" + s.order_anomaly_count + "</td></tr>"
      ).join("") + "</tbody></table></div>";
    const anomHtml = f.anomalies.length
      ? "<div class='table-scroll'><table><thead><tr><th>user_id</th><th>job_id</th><th>batch_id</th><th>乱序原因</th></tr></thead><tbody>" +
        f.anomalies.map(a => "<tr><td>" + esc(a.user_id) + "</td><td>" + esc(a.job_id) + "</td><td>" + esc(a.batch_id) + "</td><td>" + esc(a.reasons.join(", ")) + "</td></tr>").join("") +
        "</tbody></table></div>"
      : "<div class='muted'>无乱序异常。</div>";

    document.getElementById("funnel-report").innerHTML =
      "<div class='muted' style='margin-bottom:8px;'>观察截止时间 as_of_ts：<strong>" + esc(f.as_of_ts) + "</strong>（仅纳入距截止时间 ≥ 7 天 / 604800 秒的成熟提交计算 7 日推进率）</div>" +
      "<div class='grid-3' style='margin-bottom:12px;'>" +
      "<div class='kpi'><div class='muted'>成熟提交数 mature_submit_count</div><div class='val'>" + o.mature_submit_count + "</div></div>" +
      "<div class='kpi'><div class='muted'>未满窗口排除 immature_excluded_count</div><div class='val'>" + o.immature_excluded_count + "</div></div>" +
      "<div class='kpi'><div class='muted'>7 日推进率 / 乱序异常</div><div class='val'>" + esc(fmtRate(o["7d_advance_rate"])) + " · 异常 " + o.order_anomaly_count + "</div></div>" +
      "</div>" +
      "<h3>主路径（view → check → submit → advance）与可选分支（save）</h3>" +
      bar("1. view 浏览", o.view_count, false) +
      bar("2. check 核对", o.check_count, false) +
      bar("↳ save 收藏（可选）", o.save_count, true) +
      bar("3. submit 提交", o.submit_count, false) +
      bar("4. advance 推进", o.advance_count, false) +
      groupTable("按来源渠道拆分（by_source_channel）", f.by_source_channel) +
      groupTable("按岗位方向拆分（by_role_track）", f.by_role_track) +
      "<h3 style='margin-top:16px;'>时间戳乱序异常（已从全部转化统计中排除）</h3>" + anomHtml;
  }}

  // Tab switching + keyboard ArrowLeft/ArrowRight
  const tabBtns = Array.from(document.querySelectorAll("nav.tabs button[role='tab']"));
  function activateTab(tabId) {{
    tabBtns.forEach(b => {{
      const active = b.dataset.tab === tabId;
      b.classList.toggle("active", active);
      b.setAttribute("aria-selected", active ? "true" : "false");
    }});
    document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === tabId));
  }}
  tabBtns.forEach((btn, idx) => {{
    btn.addEventListener("click", () => activateTab(btn.dataset.tab));
    btn.addEventListener("keydown", e => {{
      if (e.key === "ArrowRight") {{
        const next = tabBtns[(idx + 1) % tabBtns.length];
        next.focus();
        activateTab(next.dataset.tab);
      }} else if (e.key === "ArrowLeft") {{
        const prev = tabBtns[(idx - 1 + tabBtns.length) % tabBtns.length];
        prev.focus();
        activateTab(prev.dataset.tab);
      }}
    }});
  }});

  document.querySelectorAll("#split-toggle button").forEach(btn => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll("#split-toggle button").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      state.activeSplit = btn.dataset.split;
      renderEvaluation();
    }});
  }});

  document.getElementById("reset-demo").addEventListener("click", () => {{
    resetState();
    document.querySelectorAll("#split-toggle button").forEach(b => {{
      b.classList.toggle("active", b.dataset.split === "holdout");
    }});
    renderWorkbench();
    renderEvaluation();
  }});

  document.getElementById("copy-sql").addEventListener("click", () => {{
    const txt = DATA.funnel_sql;
    if (navigator.clipboard && navigator.clipboard.writeText) {{
      navigator.clipboard.writeText(txt).catch(() => {{}});
    }}
    const btn = document.getElementById("copy-sql");
    btn.textContent = "已复制";
    setTimeout(() => {{ btn.textContent = "复制 SQL"; }}, 1200);
  }});

  resetState();
  renderWorkbench();
  renderEvaluation();
  renderFunnel();
}})();
</script>
</body>
</html>
"""


def write_site(html_text: str, output_path: str | Path) -> dict[str, Any]:
    """Write the offline HTML and its sibling stylesheet."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    css = Path(__file__).with_name("tokens.css").read_text(encoding="utf-8")
    out.with_name("tokens.css").write_text(css, encoding="utf-8", newline="\n")
    data = html_text.encode("utf-8")
    out.write_bytes(data)
    return {"output_path": str(output_path), "byte_count": len(data)}
