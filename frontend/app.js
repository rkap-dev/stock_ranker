"use strict";

// ── Constants ─────────────────────────────────────────────────────────────
const ALL_PERIODS = ["6m", "3m", "1m", "2w", "1w", "1d"];
const API_RANK = "/api/rank";
const API_PARSE = "/api/parse-csv";

const TICKER_RE = /^[A-Za-z0-9.\-^=]{1,15}$/;
const JUNK = new Set(["DATE","PRICE","SYMBOL","TICKER","TICK","NAME","COMPANY",
                       "OPEN","CLOSE","HIGH","LOW","VOLUME","ADJ","NULL","NONE",
                       "NA","N/A","NAN"]);

// ── State ─────────────────────────────────────────────────────────────────
let lastPivotRows = [];        // one object per symbol for CSV export / re-sort
let sortCol = "6m";
let sortDir = "desc";          // "asc" | "desc"
let uploadedSymbols = [];
let uploadedNameHints = {};

// ── DOM refs ──────────────────────────────────────────────────────────────
const elFile       = () => document.getElementById("csv-file");
const elFileLabel  = () => document.getElementById("file-label");
const elDropZone   = () => document.getElementById("drop-zone");
const elPaste      = () => document.getElementById("csv-paste");
const elFetchNames = () => document.getElementById("fetch-names");
const elBtnRank    = () => document.getElementById("btn-rank");
const elBtnExport  = () => document.getElementById("btn-export");
const elBtnClear   = () => document.getElementById("btn-clear");
const elStatus     = () => document.getElementById("status-bar");
const elResults    = () => document.getElementById("results-container");
const elBody       = () => document.getElementById("results-body");
const elSummary    = () => document.getElementById("results-summary");
const elErrors     = () => document.getElementById("errors-container");
const elErrorsList = () => document.getElementById("errors-list");

// ── Init ──────────────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
});

// ── Event Binding ─────────────────────────────────────────────────────────
function bindEvents() {
  // File input change
  elFile().addEventListener("change", handleFileChange);

  // Drag & drop
  const dz = elDropZone();
  dz.addEventListener("dragover", e => { e.preventDefault(); dz.classList.add("drag-over"); });
  dz.addEventListener("dragleave", () => dz.classList.remove("drag-over"));
  dz.addEventListener("drop", e => {
    e.preventDefault();
    dz.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file) processUploadedFile(file);
  });

  // Rank button
  elBtnRank().addEventListener("click", handleRank);

  // Export button
  elBtnExport().addEventListener("click", exportToCSV);

  // Clear button
  elBtnClear().addEventListener("click", handleClear);

  // Sortable headers
  document.querySelectorAll("thead th.sortable").forEach(th => {
    th.addEventListener("click", () => handleSort(th.dataset.col));
  });

  // Clear uploaded file if paste is edited
  elPaste().addEventListener("input", () => {
    if (elPaste().value.trim()) {
      uploadedSymbols = [];
      uploadedNameHints = {};
      elFileLabel().textContent = "Choose CSV / drag & drop";
      elFile().value = "";
    }
  });
}

// ── File Handling ─────────────────────────────────────────────────────────
function handleFileChange() {
  const file = elFile().files[0];
  if (file) processUploadedFile(file);
}

async function processUploadedFile(file) {
  elFileLabel().textContent = `${file.name}`;
  elPaste().value = "";   // clear paste area when file is chosen

  showStatus("Parsing file…", "loading");

  const formData = new FormData();
  formData.append("file", file);

  try {
    const resp = await fetch(API_PARSE, { method: "POST", body: formData });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      showStatus(`Parse error: ${err.detail || resp.statusText}`, "error");
      return;
    }
    const data = await resp.json();
    uploadedSymbols = data.symbols;
    uploadedNameHints = data.name_hints || {};
    showStatus(
      `Parsed ${uploadedSymbols.length} symbol${uploadedSymbols.length !== 1 ? "s" : ""}` +
      (Object.keys(uploadedNameHints).length ? ` with ${Object.keys(uploadedNameHints).length} company names` : ""),
      "success"
    );
  } catch (e) {
    showStatus(`Network error while parsing file: ${e.message}`, "error");
  }
}

// ── Client-side symbol tokenizer (for paste input) ────────────────────────
function parseTextToSymbols(text) {
  const seen = new Set();
  const result = [];
  text.split(/[\n,;\r\t]+/).forEach(token => {
    const t = token.trim().toUpperCase();
    if (!t || !TICKER_RE.test(t) || JUNK.has(t) || /^\d+$/.test(t)) return;
    if (!seen.has(t)) { seen.add(t); result.push(t); }
  });
  return result;
}

// ── Rank Handler ──────────────────────────────────────────────────────────
async function handleRank() {
  let symbols = [];
  let nameHints = {};

  if (uploadedSymbols.length > 0) {
    symbols = uploadedSymbols;
    nameHints = uploadedNameHints;
  } else {
    symbols = parseTextToSymbols(elPaste().value);
  }

  if (!symbols.length) {
    showStatus("No valid ticker symbols found. Enter symbols in the text area or upload a CSV.", "error");
    return;
  }

  const fetchNames = elFetchNames().checked;

  showStatus(`Fetching data for ${symbols.length} symbol${symbols.length !== 1 ? "s" : ""}…`, "loading");
  elBtnRank().disabled = true;
  elBtnExport().disabled = true;
  hideResults();

  try {
    const resp = await fetch(API_RANK, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ symbols, periods: ALL_PERIODS, fetch_names: fetchNames, name_hints: nameHints }),
    });

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      showStatus(`Server error: ${err.detail || resp.statusText}`, "error");
      return;
    }

    const data = await resp.json();
    lastPivotRows = pivotResults(data.results);

    renderPivotTable(lastPivotRows);
    renderErrors(data.errors);

    const msg = `${lastPivotRows.length} symbol${lastPivotRows.length !== 1 ? "s" : ""}` +
      (data.errors.length ? ` · ${data.errors.length} error${data.errors.length !== 1 ? "s" : ""}` : "");
    showStatus(msg, "success");
    elBtnExport().disabled = lastPivotRows.length === 0;
  } catch (e) {
    showStatus(`Network error: ${e.message}`, "error");
  } finally {
    elBtnRank().disabled = false;
  }
}

// ── Pivot Logic ───────────────────────────────────────────────────────────
function pivotResults(flatResults) {
  // flatResults: [{symbol, name, period, return_pct}, ...]
  // Returns: [{symbol, name, "6m": 1.23, "3m": 4.5, ...}, ...]  in upload order
  const map = {};
  const order = [];
  for (const r of flatResults) {
    if (!map[r.symbol]) { map[r.symbol] = { symbol: r.symbol, name: r.name }; order.push(r.symbol); }
    if (r.name && !map[r.symbol].name) map[r.symbol].name = r.name;
    map[r.symbol][r.period] = r.return_pct;   // null/missing → undefined → rendered as "—"
  }
  return order.map(sym => map[sym]);
}

// ── Table Rendering ───────────────────────────────────────────────────────
function renderPivotTable(rows) {
  const tbody = elBody();
  tbody.innerHTML = "";
  if (!rows.length) { elResults().classList.add("hidden"); return; }
  rows.forEach(row => tbody.appendChild(buildPivotRow(row)));
  elSummary().textContent = `${rows.length} symbol${rows.length !== 1 ? "s" : ""}`;
  elResults().classList.remove("hidden");
}

function buildPivotRow(row) {
  const tr = document.createElement("tr");
  const symTd = `<td>${esc(row.symbol)}</td>`;
  const nameTd = `<td title="${esc(row.name||"")}">${esc(row.name||"—")}</td>`;
  const periodTds = ALL_PERIODS.map(p => {
    const pct = row[p];
    if (pct == null) return `<td class="return-cell no-data">—</td>`;
    const { bg, fg } = returnColor(pct);
    const sign = pct >= 0 ? "+" : "";
    return `<td class="return-cell" style="background:${bg};color:${fg};">${sign}${pct.toFixed(2)}%</td>`;
  }).join("");
  tr.innerHTML = symTd + nameTd + periodTds;
  return tr;
}

// ── Color Coding ──────────────────────────────────────────────────────────
function returnColor(pct) {
  const MAX = 30;
  const intensity = Math.min(Math.abs(pct), MAX) / MAX;   // 0 → 1
  const lightness = Math.round(90 - intensity * 55);       // 90% pale → 35% vivid
  const hue = pct >= 0 ? 120 : 0;                          // green : red
  const bg = `hsl(${hue}, 65%, ${lightness}%)`;
  const fg = Math.abs(pct) > 5 ? "#ffffff" : "#1a1a2e";
  return { bg, fg };
}

// ── Sorting ───────────────────────────────────────────────────────────────
function handleSort(col) {
  if (sortCol === col) sortDir = sortDir === "asc" ? "desc" : "asc";
  else { sortCol = col; sortDir = col === "symbol" || col === "name" ? "asc" : "desc"; }

  // Update header indicators
  document.querySelectorAll("thead th.sortable").forEach(th => {
    th.classList.remove("sort-asc", "sort-desc");
    if (th.dataset.col === sortCol) th.classList.add(`sort-${sortDir}`);
  });

  const sorted = [...lastPivotRows].sort((a, b) => {
    const va = a[sortCol] ?? null;
    const vb = b[sortCol] ?? null;
    // Nulls (missing period data) always sink to bottom
    if (va === null && vb === null) return 0;
    if (va === null) return 1;
    if (vb === null) return -1;
    if (typeof va === "number") return sortDir === "asc" ? va - vb : vb - va;
    return sortDir === "asc"
      ? String(va).localeCompare(String(vb))
      : String(vb).localeCompare(String(va));
  });
  renderPivotTable(sorted);
}

// ── Errors ────────────────────────────────────────────────────────────────
function renderErrors(errors) {
  const container = elErrors();
  const list = elErrorsList();
  list.innerHTML = "";

  if (!errors.length) {
    container.classList.add("hidden");
    return;
  }

  errors.forEach(e => {
    const li = document.createElement("li");
    li.textContent = `${e.symbol} [${e.period}]: ${e.error}`;
    list.appendChild(li);
  });
  container.classList.remove("hidden");
}

// ── CSV Export ────────────────────────────────────────────────────────────
function exportToCSV() {
  if (!lastPivotRows.length) return;

  const COLS = ["symbol", "name", ...ALL_PERIODS];
  const header = COLS.join(",");
  const rows = lastPivotRows.map(row =>
    COLS.map(col => {
      const val = row[col] == null ? "" : String(row[col]);
      return val.includes(",") || val.includes('"') ? `"${val.replace(/"/g, '""')}"` : val;
    }).join(",")
  );

  const csv = [header, ...rows].join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);

  const a = document.createElement("a");
  a.href = url;
  a.download = `stock_ranks_${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

// ── Clear ─────────────────────────────────────────────────────────────────
function handleClear() {
  elPaste().value = "";
  elFile().value = "";
  elFileLabel().textContent = "Choose CSV / drag & drop";
  uploadedSymbols = [];
  uploadedNameHints = {};
  lastPivotRows = [];
  hideResults();
  elErrors().classList.add("hidden");
  elStatus().classList.add("hidden");
  elBtnExport().disabled = true;
}

function hideResults() {
  elResults().classList.add("hidden");
  elBody().innerHTML = "";
}

// ── Utilities ─────────────────────────────────────────────────────────────
function showStatus(msg, type) {
  const el = elStatus();
  el.textContent = msg;
  el.className = type;   // "loading" | "success" | "error"
  el.classList.remove("hidden");
}

function esc(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
