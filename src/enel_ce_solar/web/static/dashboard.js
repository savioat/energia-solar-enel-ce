"use strict";

const dashState = {
  payload: null,
  moneyMode: "monthly",        // "monthly" | "savings" | "cumulative"
  energyMode: "gd",            // "gd" | "history"
  lineMetric: "consumo_kwh",   // "consumo_kwh" | "valor_total" | "desconto_solar_rs" | "saldo_creditos_kwh"
  hiddenLineUcs: new Set(),
  consumptionView: "matrix",   // "matrix" | "timeline"
  creditsChartMode: "balance", // "balance" | "flow"
  creditsTableMode: "uc",      // "uc" | "ledger"
};

const fmtBRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const fmtNum = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
const fmtKwh = (v) => (v === null || v === undefined ? "—" : `${fmtNum.format(v)} kWh`);
const fmtPct = (v) => (v === null || v === undefined ? "—" : `${fmtNum.format(v)}%`);
const fmtMoney = (v) => (v === null || v === undefined ? "—" : fmtBRL.format(v));
const fmtTariff = (v) => (v === null || v === undefined ? "—" : `R$ ${Number(v).toFixed(2).replace(".", ",")}/kWh`);

const MONTHS_SHORT = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"];

function fmtRef(ref) {
  if (!ref || !ref.includes("-")) return ref || "—";
  const [year, month] = ref.split("-");
  const idx = Number(month) - 1;
  if (idx >= 0 && idx < 12) return `${MONTHS_SHORT[idx]}/${year.slice(-2)}`;
  return ref;
}

function fmtDateBR(iso) {
  if (!iso || !iso.includes("-")) return iso || "—";
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y}`;
}

function fmtSigned(val, formatter) {
  if (val === null || val === undefined) return "—";
  const prefix = val > 0 ? "+" : "";
  return `${prefix}${formatter(val)}`;
}

const dEls = {
  status: document.getElementById("dashboard-status"),
  filterForm: document.getElementById("filter-form"),
  filterUc: document.getElementById("filter-uc"),
  filterEndereco: document.getElementById("filter-endereco"),
  filterStart: document.getElementById("filter-start"),
  filterEnd: document.getElementById("filter-end"),
  btnClearFilters: document.getElementById("btn-clear-filters"),
  btnRefresh: document.getElementById("btn-refresh-dashboard"),
  btnPrintPdf: document.getElementById("btn-print-pdf"),
  printFiltersLine: document.getElementById("print-filters-line"),
  emptyState: document.getElementById("empty-state"),
  kpiSection: document.getElementById("kpi-section"),
  chartMoneySection: document.getElementById("chart-money-section"),
  chartEnergySection: document.getElementById("chart-energy-section"),
  comparatorSection: document.getElementById("comparator-section"),
  yoySection: document.getElementById("yoy-section"),
  categoriesSection: document.getElementById("categories-section"),
  gdAllocationSection: document.getElementById("gd-allocation-section"),
  gdAllocationSubtitle: document.getElementById("gd-allocation-subtitle"),
  gdMetricDisp: document.getElementById("gd-metric-disp"),
  gdMetricSpent: document.getElementById("gd-metric-spent"),
  gdMetricUtil: document.getElementById("gd-metric-util"),
  gdMetricNet: document.getElementById("gd-metric-net"),
  gdUcBars: document.getElementById("gd-uc-bars"),
  gdUcTbody: document.getElementById("gd-uc-tbody"),
  gdMonthlyBlock: document.getElementById("gd-monthly-block"),
  gdMonthlyTbody: document.getElementById("gd-monthly-tbody"),
  monthlyTableSection: document.getElementById("monthly-table-section"),
  billingItemsSection: document.getElementById("billing-items-section"),
  billingItemsSummary: document.getElementById("billing-items-summary"),
  itemsFilterRef: document.getElementById("items-filter-ref"),
  itemsFilterCat: document.getElementById("items-filter-cat"),
  billingItemsTbody: document.getElementById("billing-items-tbody"),
  kpiEconomiaTotal: document.getElementById("kpi-economia-total"),
  kpiEconomiaSub: document.getElementById("kpi-economia-sub"),
  kpiTotalPago: document.getElementById("kpi-total-pago"),
  kpiPagoSub: document.getElementById("kpi-pago-sub"),
  kpiConsumoTotal: document.getElementById("kpi-consumo-total"),
  kpiConsumoSub: document.getElementById("kpi-consumo-sub"),
  kpiCustoKwh: document.getElementById("kpi-custo-kwh"),
  kpiKwhSub: document.getElementById("kpi-kwh-sub"),
  btnModeMonthly: document.getElementById("btn-mode-monthly"),
  btnModeSavings: document.getElementById("btn-mode-savings"),
  btnModeCumulative: document.getElementById("btn-mode-cumulative"),
  chartMoneyHost: document.getElementById("chart-money-host"),
  chartMoneyCaption: document.getElementById("chart-money-caption"),
  btnEnergyGd: document.getElementById("btn-energy-gd"),
  btnEnergyHistory: document.getElementById("btn-energy-history"),
  chartEnergyHost: document.getElementById("chart-energy-host"),
  chartEnergyCaption: document.getElementById("chart-energy-caption"),
  chartUcLinesSection: document.getElementById("chart-uc-lines-section"),
  chartUcLinesHost: document.getElementById("chart-uc-lines-host"),
  chartUcLinesLegend: document.getElementById("chart-uc-lines-legend"),
  chartUcLinesCaption: document.getElementById("chart-uc-lines-caption"),
  missingInvoicesSection: document.getElementById("missing-invoices-section"),
  missingInvoicesSummary: document.getElementById("missing-invoices-summary"),
  missingFilterUc: document.getElementById("missing-filter-uc"),
  btnCopyMissing: document.getElementById("btn-copy-missing"),
  missingInvoicesTbody: document.getElementById("missing-invoices-tbody"),
  compareA: document.getElementById("compare-a"),
  compareB: document.getElementById("compare-b"),
  compareCards: document.getElementById("compare-cards"),
  yoyTbody: document.getElementById("yoy-tbody"),
  categoriesBars: document.getElementById("categories-bars"),
  monthlyTbody: document.getElementById("monthly-tbody"),
  chartTooltip: document.getElementById("chart-tooltip"),
  consumptionAnalysisSection: document.getElementById("consumption-analysis-section"),
  consAnalysisSubtitle: document.getElementById("cons-analysis-subtitle"),
  btnConsMatrix: document.getElementById("btn-cons-matrix"),
  btnConsTimeline: document.getElementById("btn-cons-timeline"),
  projKwhLabel: document.getElementById("proj-kwh-label"),
  projKwhVal: document.getElementById("proj-kwh-val"),
  projKwhSub: document.getElementById("proj-kwh-sub"),
  projMoneyVal: document.getElementById("proj-money-val"),
  projMoneySub: document.getElementById("proj-money-sub"),
  trendMainVal: document.getElementById("trend-main-val"),
  trendMainSub: document.getElementById("trend-main-sub"),
  trendYoyVal: document.getElementById("trend-yoy-val"),
  trendYoySub: document.getElementById("trend-yoy-sub"),
  projExplanation: document.getElementById("proj-explanation"),
  consMatrixWrap: document.getElementById("cons-matrix-wrap"),
  consMatrixTbody: document.getElementById("cons-matrix-tbody"),
  consMatrixFootnote: document.getElementById("cons-matrix-footnote"),
  consTimelineWrap: document.getElementById("cons-timeline-wrap"),
  consTimelineTbody: document.getElementById("cons-timeline-tbody"),
  creditsAnalysisSection: document.getElementById("credits-analysis-section"),
  creditsAnalysisSubtitle: document.getElementById("credits-analysis-subtitle"),
  btnCreditsChartBalance: document.getElementById("btn-credits-chart-balance"),
  btnCreditsChartFlow: document.getElementById("btn-credits-chart-flow"),
  credKpiTotal: document.getElementById("cred-kpi-total"),
  credKpiTotalSub: document.getElementById("cred-kpi-total-sub"),
  credKpiValor: document.getElementById("cred-kpi-valor"),
  credKpiValorSub: document.getElementById("cred-kpi-valor-sub"),
  credKpiAutonomia: document.getElementById("cred-kpi-autonomia"),
  credKpiAutonomiaSub: document.getElementById("cred-kpi-autonomia-sub"),
  credKpiExpCard: document.getElementById("cred-kpi-exp-card"),
  credKpiExpirar: document.getElementById("cred-kpi-expirar"),
  credKpiExpirarSub: document.getElementById("cred-kpi-expirar-sub"),
  creditsInsightsList: document.getElementById("credits-insights-list"),
  creditsUcCards: document.getElementById("credits-uc-cards"),
  chartCreditsHost: document.getElementById("chart-credits-host"),
  chartCreditsCaption: document.getElementById("chart-credits-caption"),
  btnCreditsTblUc: document.getElementById("btn-credits-tbl-uc"),
  btnCreditsTblLedger: document.getElementById("btn-credits-tbl-ledger"),
  creditsUcTableWrap: document.getElementById("credits-uc-table-wrap"),
  creditsUcTbody: document.getElementById("credits-uc-tbody"),
  creditsLedgerWrap: document.getElementById("credits-ledger-wrap"),
  creditsLedgerTbody: document.getElementById("credits-ledger-tbody"),
  pdfDialog: document.getElementById("pdf-picker-dialog"),
  pdfDialogTitle: document.getElementById("pdf-dialog-title"),
  pdfDialogSubtitle: document.getElementById("pdf-dialog-subtitle"),
  pdfDialogList: document.getElementById("pdf-dialog-list"),
};

function getInvoicesForRef(ref, ucFilter = null) {
  if (!ref) return [];
  const list = dashState.payload?.invoices_by_ref?.[ref] || [];
  if (ucFilter) {
    return list.filter((inv) => inv.uc === ucFilter);
  }
  return list;
}

function openPdfPickerDialog(ref, invoices) {
  if (!dEls.pdfDialog) return;
  dEls.pdfDialogTitle.textContent = `Faturas PDF — ${fmtRef(ref)} (${ref})`;
  dEls.pdfDialogSubtitle.textContent =
    `${invoices.length} fatura(s) disponível(is) neste período. Clique em "Abrir PDF" para validar os valores originais em nova aba.`;
  dEls.pdfDialogList.replaceChildren();

  for (const inv of invoices) {
    const row = document.createElement("div");
    row.className = `pdf-dialog-item${inv.is_geradora ? " is-generator" : ""}`;

    const meta = document.createElement("div");
    meta.className = "pdf-dialog-meta";
    meta.appendChild(createUcBadge(inv.uc, inv.is_geradora, inv.uc_apelido));

    if (inv.endereco) {
      const addr = document.createElement("span");
      addr.className = "credit-uc-addr";
      addr.textContent = inv.endereco;
      meta.appendChild(addr);
    }

    const stats = document.createElement("span");
    stats.className = "pdf-dialog-stats";
    const parts = [
      `Valor: ${fmtMoney(inv.valor_total)}`,
      `Consumo: ${fmtKwh(inv.consumo_kwh)}`,
    ];
    if (inv.desconto_solar_rs !== null && inv.desconto_solar_rs !== undefined) {
      parts.push(`Econ.: ${fmtMoney(inv.desconto_solar_rs)}`);
    }
    if (inv.saldo_creditos_kwh !== null && inv.saldo_creditos_kwh !== undefined) {
      parts.push(`Saldo: ${fmtKwh(inv.saldo_creditos_kwh)}`);
    }
    stats.textContent = parts.join(" · ");
    meta.appendChild(stats);

    const link = document.createElement("a");
    link.href = inv.pdf_url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.className = "btn btn-primary btn-sm";
    link.textContent = "Abrir PDF ↗";
    link.addEventListener("click", () => {
      if (dEls.pdfDialog.open) dEls.pdfDialog.close();
    });

    row.append(meta, link);
    dEls.pdfDialogList.appendChild(row);
  }

  if (!dEls.pdfDialog.open) {
    dEls.pdfDialog.showModal();
  }
}

function openPdfForRef(ref, opts = {}) {
  const { faturaId = null, uc = null } = opts;
  if (faturaId) {
    const url = `/api/invoices/${encodeURIComponent(faturaId)}/pdf`;
    window.open(url, "_blank", "noopener,noreferrer");
    return;
  }
  const invoices = getInvoicesForRef(ref, uc);
  if (invoices.length === 0) {
    setStatus(`Nenhum arquivo PDF disponível para o período ${ref}.`, "warn");
    return;
  }
  if (invoices.length === 1) {
    window.open(invoices[0].pdf_url, "_blank", "noopener,noreferrer");
    return;
  }
  openPdfPickerDialog(ref, invoices);
}

function createRefPdfEl(ref, label, opts = {}) {
  const { faturaId = null, uc = null } = opts;
  const invoices = faturaId ? [{ fatura_id: faturaId }] : getInvoicesForRef(ref, uc);
  if (!ref || invoices.length === 0) {
    const span = document.createElement("span");
    span.textContent = label || ref || "—";
    return span;
  }

  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "ref-pdf-btn";
  const countHint = !faturaId && invoices.length > 1 ? ` (${invoices.length} UCs)` : "";
  btn.title = `Clique para abrir o PDF de ${fmtRef(ref)} (${ref})${countHint}`;
  btn.setAttribute("aria-label", `Abrir PDF da fatura de ${fmtRef(ref)} (${ref})${countHint}`);

  const txt = document.createElement("span");
  txt.textContent = label || `${fmtRef(ref)} (${ref})`;
  const ico = document.createElement("span");
  ico.className = "ref-pdf-icon no-print";
  ico.setAttribute("aria-hidden", "true");
  ico.textContent = "↗";

  btn.append(txt, ico);
  btn.addEventListener("click", (ev) => {
    ev.stopPropagation();
    openPdfForRef(ref, opts);
  });
  return btn;
}

function bindChartPdfClick(el, ref) {
  if (!ref || getInvoicesForRef(ref).length === 0) return;
  el.addEventListener("click", () => openPdfForRef(ref));
  el.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault();
      openPdfForRef(ref);
    }
  });
}

function getActiveUcVisuals(payload) {
  const profiles = payload?.filters?.uc_profiles || [];
  const profileMap = new Map(profiles.map((p) => [p.uc, p]));
  const presentSet = new Set();
  for (const m of payload?.monthly_series || []) {
    if (m.uc) presentSet.add(m.uc);
  }
  for (const r of payload?.consumption_analysis?.timeline_rows || []) {
    for (const u of Object.keys(r.consumo_por_uc || {})) presentSet.add(u);
  }
  const orderedUcs = Array.from(presentSet).sort((a, b) => {
    const ga = profileMap.get(a)?.papel === "geradora" ? 0 : 1;
    const gb = profileMap.get(b)?.papel === "geradora" ? 0 : 1;
    if (ga !== gb) return ga - gb;
    return a.localeCompare(b);
  });
  const colorMap = new Map();
  const labelMap = new Map();
  orderedUcs.forEach((u, idx) => {
    colorMap.set(u, CREDIT_UC_PALETTE[idx % CREDIT_UC_PALETTE.length]);
    const p = profileMap.get(u);
    const star = p?.papel === "geradora" ? "★ " : "";
    const nick = p?.apelido ? ` (${p.apelido})` : "";
    labelMap.set(u, `${star}UC ${u}${nick}`);
  });
  return { ucs: orderedUcs, colorMap, labelMap, profileMap };
}

function buildUcLegendElement(ucs, colorMap, labelMap, extraItems = []) {
  const legend = document.createElement("div");
  legend.className = "chart-legend";
  for (const u of ucs) {
    const item = document.createElement("span");
    item.className = "legend-item";
    const sw = document.createElement("span");
    sw.className = "swatch";
    sw.style.background = colorMap.get(u);
    const lbl = document.createElement("span");
    lbl.textContent = labelMap.get(u) || `UC ${u}`;
    item.append(sw, lbl);
    legend.appendChild(item);
  }
  for (const extra of extraItems) {
    const item = document.createElement("span");
    item.className = "legend-item";
    const sw = document.createElement("span");
    sw.className = `swatch ${extra.swatchClass}`;
    const lbl = document.createElement("span");
    lbl.textContent = extra.label;
    item.append(sw, lbl);
    legend.appendChild(item);
  }
  return legend;
}

function showTooltip(text, clientX, clientY) {
  const tip = dEls.chartTooltip;
  if (!tip) return;
  tip.textContent = text;
  tip.hidden = false;
  const pad = 12;
  const rect = tip.getBoundingClientRect();
  let left = clientX + pad;
  let top = clientY - rect.height - pad;
  if (left + rect.width > window.innerWidth - pad) {
    left = Math.max(pad, clientX - rect.width - pad);
  }
  if (top < pad) {
    top = Math.min(window.innerHeight - rect.height - pad, clientY + pad);
  }
  tip.style.left = `${Math.round(left)}px`;
  tip.style.top = `${Math.round(top)}px`;
}

function hideTooltip() {
  if (dEls.chartTooltip) {
    dEls.chartTooltip.hidden = true;
  }
}

function bindChartTooltip(el, text) {
  el.classList.add("chart-hover-target");
  el.setAttribute("tabindex", "0");
  el.addEventListener("mouseenter", (ev) => showTooltip(text, ev.clientX, ev.clientY));
  el.addEventListener("mousemove", (ev) => showTooltip(text, ev.clientX, ev.clientY));
  el.addEventListener("mouseleave", hideTooltip);
  el.addEventListener("focus", () => {
    const r = el.getBoundingClientRect();
    showTooltip(text, r.left + r.width / 2, r.top);
  });
  el.addEventListener("blur", hideTooltip);
}

function drawYearDividers(svg, refs, getX, pad, plotH) {
  let prevYear = null;
  refs.forEach((ref, idx) => {
    if (!ref || !ref.includes("-")) return;
    const year = ref.split("-")[0];
    if (year !== prevYear) {
      const x = getX(idx);
      if (idx > 0) {
        svg.appendChild(
          svgEl("line", {
            x1: x,
            x2: x,
            y1: pad.top - 10,
            y2: pad.top + plotH,
            class: "chart-year-divider",
          })
        );
      }
      const yLbl = svgEl("text", {
        x: x + 4,
        y: pad.top - 14,
        "text-anchor": "start",
        class: "chart-year-label",
      });
      yLbl.textContent = year;
      svg.appendChild(yLbl);
      prevYear = year;
    }
  });
}

function scrollChartToEnd(hostEl, isScrollable) {
  if (!isScrollable) return;
  requestAnimationFrame(() => {
    hostEl.scrollLeft = hostEl.scrollWidth;
  });
}

function formatAxisTick(ref, compact) {
  if (!ref || !ref.includes("-")) return ref || "";
  const [year, month] = ref.split("-");
  const idx = Number(month) - 1;
  if (idx < 0 || idx >= 12) return ref;
  return compact ? MONTHS_SHORT[idx] : `${MONTHS_SHORT[idx]}/${year.slice(-2)}`;
}

function setStatus(message, tone = "ok") {
  dEls.status.textContent = message;
  dEls.status.className = `status-banner visible is-${tone}`;
}

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) {
    el.setAttribute(k, String(v));
  }
  return el;
}

function populateFilters(filters) {
  const sel = filters.selected || {};

  dEls.filterUc.replaceChildren();
  const optAll = document.createElement("option");
  optAll.value = "all";
  optAll.textContent = "Todas as UCs";
  dEls.filterUc.appendChild(optAll);
  const profiles = filters.uc_profiles || [];
  if (profiles.length > 0) {
    for (const p of profiles) {
      const opt = document.createElement("option");
      opt.value = p.uc;
      const star = p.papel === "geradora" ? "★ " : "";
      const roleTag = p.papel === "geradora" ? " (Geradora)" : "";
      const nick = p.apelido ? ` — ${p.apelido}` : "";
      opt.textContent = `${star}UC ${p.uc}${roleTag}${nick}`;
      dEls.filterUc.appendChild(opt);
    }
  } else {
    for (const uc of filters.ucs || []) {
      const opt = document.createElement("option");
      opt.value = uc;
      opt.textContent = `UC ${uc}`;
      dEls.filterUc.appendChild(opt);
    }
  }
  dEls.filterUc.value = sel.uc || "all";

  dEls.filterEndereco.replaceChildren();
  const optAllAddr = document.createElement("option");
  optAllAddr.value = "all";
  optAllAddr.textContent = "Todos os endereços";
  dEls.filterEndereco.appendChild(optAllAddr);
  for (const addr of filters.enderecos || []) {
    const opt = document.createElement("option");
    opt.value = addr;
    opt.textContent = addr;
    dEls.filterEndereco.appendChild(opt);
  }
  dEls.filterEndereco.value = sel.endereco || "all";

  const refs = filters.referencias || [];
  for (const [selectEl, placeholder, selectedVal] of [
    [dEls.filterStart, "Início", sel.start_ref || ""],
    [dEls.filterEnd, "Fim", sel.end_ref || ""],
  ]) {
    selectEl.replaceChildren();
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = placeholder;
    selectEl.appendChild(blank);
    for (const ref of refs) {
      const opt = document.createElement("option");
      opt.value = ref;
      opt.textContent = `${fmtRef(ref)} (${ref})`;
      selectEl.appendChild(opt);
    }
    selectEl.value = selectedVal;
  }
}

function renderKpis(summary) {
  dEls.kpiEconomiaTotal.textContent = fmtMoney(summary.total_economizado_solar_rs);
  dEls.kpiEconomiaSub.textContent =
    `${fmtPct(summary.percentual_economia_pct)} de redução · média ${fmtMoney(summary.media_mensal_economizada_rs)}/mês · projeção ${fmtMoney(summary.projecao_economia_anual_rs)}/ano`;

  dEls.kpiTotalPago.textContent = fmtMoney(summary.total_pago_rs);
  dEls.kpiPagoSub.textContent =
    `Sem solar: ${fmtMoney(summary.total_sem_solar_estimado_rs)} (${summary.qtd_faturas} fatura(s), média ${fmtMoney(summary.media_mensal_paga_rs)}/mês)`;

  dEls.kpiConsumoTotal.textContent = fmtKwh(summary.consumo_total_kwh);
  dEls.kpiConsumoSub.textContent =
    `Compensado GD: ${fmtKwh(summary.energia_compensada_total_kwh)} (${fmtPct(summary.taxa_compensacao_pct)}) · saldo atual: ${fmtKwh(summary.saldo_creditos_atual_kwh)}`;

  dEls.kpiCustoKwh.textContent = fmtTariff(summary.custo_medio_kwh_real);
  const diffKwh = summary.economia_por_kwh_rs !== null ? fmtTariff(summary.economia_por_kwh_rs) : "—";
  dEls.kpiKwhSub.textContent =
    `Sem solar: ${fmtTariff(summary.custo_medio_kwh_sem_solar)} · economia de ${diffKwh}`;
}

function renderMoneyChart(series) {
  dEls.chartMoneyHost.replaceChildren();
  hideTooltip();
  if (!series || series.length === 0) return;

  const isCompact = series.length > 14;
  const height = isCompact ? 305 : 290;
  const pad = { top: 36, right: 24, bottom: isCompact ? 42 : 48, left: 78 };
  const slotTarget = isCompact ? 38 : 64;
  const width = isCompact ? Math.max(880, pad.left + pad.right + series.length * slotTarget) : 880;
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label":
      dashState.moneyMode === "monthly"
        ? "Gráfico mensal de valor pago e economia solar em ordem cronológica contínua"
        : "Gráfico de economia solar acumulada no período",
    class: "chart-svg",
  });
  if (isCompact) {
    svg.style.minInlineSize = `${width}px`;
  }

  const withDataCount = series.filter((m) => m.has_data !== false).length;
  const missingCount = series.length - withDataCount;
  const { ucs: activeUcs, colorMap: ucColors, labelMap: ucLabels } = getActiveUcVisuals(dashState.payload);
  const isMultiUc = activeUcs.length > 1;

  if (dashState.moneyMode === "monthly" || dashState.moneyMode === "savings") {
    const isSavingsOnly = dashState.moneyMode === "savings";
    const maxVal =
      Math.max(
        ...series.map((m) => {
          if (m.has_data === false) return 0;
          if (isSavingsOnly) return m.desconto_solar_rs || 0;
          if (isMultiUc) return m.valor_total || 0;
          return m.valor_sem_solar_estimado_rs || 0;
        }),
        1
      ) * 1.15;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = fmtBRL.format(val);
      svg.appendChild(lbl);
    }

    const slotW = plotW / series.length;
    const barW = isCompact
      ? Math.min(28, Math.max(12, slotW * 0.68))
      : Math.min(72, Math.max(24, slotW * 0.52));

    drawYearDividers(
      svg,
      series.map((m) => m.referencia),
      (idx) => pad.left + slotW * idx,
      pad,
      plotH
    );

    series.forEach((m, idx) => {
      const cx = pad.left + slotW * idx + slotW / 2;
      const x = cx - barW / 2;

      if (m.has_data === false) {
        const emptyH = 14;
        const rectEmpty = svgEl("rect", {
          x,
          y: pad.top + plotH - emptyH,
          width: barW,
          height: emptyH,
          rx: 2,
          class: "bar-empty",
        });
        const tipText = `${m.referencia} (${fmtRef(m.referencia)})\nSem fatura registrada neste período`;
        const t = svgEl("title");
        t.textContent = tipText;
        rectEmpty.appendChild(t);
        bindChartTooltip(rectEmpty, tipText);
        svg.appendChild(rectEmpty);
      } else if (isMultiUc) {
        // Barras empilhadas com cor distinta para cada UC
        const field = isSavingsOnly ? "desconto_solar_rs" : "valor_total";
        const byUc = m.by_uc || {};
        const gBar = svgEl("g");
        let yCursor = pad.top + plotH;
        const ucLines = [];
        for (const uKey of activeUcs) {
          const uData = byUc[uKey];
          const v = uData ? Number(uData[field] || 0) : 0;
          if (v <= 0) continue;
          const segH = (v / maxVal) * plotH;
          yCursor -= segH;
          gBar.appendChild(
            svgEl("rect", {
              x,
              y: yCursor,
              width: barW,
              height: Math.max(segH, 1),
              rx: 1.5,
              fill: ucColors.get(uKey),
            })
          );
          ucLines.push(`${ucLabels.get(uKey)}: ${fmtMoney(v)}`);
        }
        const totalVal = isSavingsOnly ? m.desconto_solar_rs || 0 : m.valor_total || 0;
        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)} · ${m.qtd_ucs} UC(s))\n` +
          `${isSavingsOnly ? "Economia solar total" : "Valor pago total"}: ${fmtMoney(totalVal)}\n` +
          `${isSavingsOnly ? "Valor pago" : "Economia solar"}: ${fmtMoney(isSavingsOnly ? m.valor_total : m.desconto_solar_rs)}\n` +
          (ucLines.length > 0 ? `${ucLines.join("\n")}\n` : "") +
          "Clique para abrir o PDF";
        const t = svgEl("title");
        t.textContent = tipText;
        gBar.appendChild(t);
        bindChartTooltip(gBar, tipText);
        bindChartPdfClick(gBar, m.referencia);
        svg.appendChild(gBar);

        if (!isCompact && totalVal > 0) {
          const topLbl = svgEl("text", {
            x: cx,
            y: Math.max(18, yCursor - 6),
            "text-anchor": "middle",
            class: isSavingsOnly ? "chart-val-solar" : "chart-axis-sub",
          });
          topLbl.textContent = fmtMoney(totalVal);
          svg.appendChild(topLbl);
        }
      } else if (isSavingsOnly) {
        const saved = m.desconto_solar_rs || 0;
        const savedH = (saved / maxVal) * plotH;
        const ySaved = pad.top + plotH - savedH;
        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)})\n` +
          `Economia solar: ${fmtMoney(saved)} (${fmtPct(m.economia_pct)})\n` +
          `Valor pago: ${fmtMoney(m.valor_total)}`;
        const rectSaved = svgEl("rect", {
          x,
          y: ySaved,
          width: barW,
          height: Math.max(savedH, 0),
          rx: 3,
          class: "bar-solar",
        });
        const t = svgEl("title");
        t.textContent = tipText;
        rectSaved.appendChild(t);
        bindChartTooltip(rectSaved, `${tipText}\nClique para abrir o PDF`);
        bindChartPdfClick(rectSaved, m.referencia);
        svg.appendChild(rectSaved);

        if (!isCompact) {
          const topLbl = svgEl("text", { x: cx, y: Math.max(18, ySaved - 6), "text-anchor": "middle", class: "chart-val-solar" });
          topLbl.textContent = fmtMoney(saved);
          svg.appendChild(topLbl);
        }
      } else {
        const paid = m.valor_total || 0;
        const saved = m.desconto_solar_rs || 0;
        const paidH = (paid / maxVal) * plotH;
        const savedH = (saved / maxVal) * plotH;
        const yPaid = pad.top + plotH - paidH;
        const ySaved = yPaid - savedH;

        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)})\n` +
          `Valor pago: ${fmtMoney(paid)}\n` +
          `Economia solar: ${fmtMoney(saved)} (${fmtPct(m.economia_pct)})\n` +
          `Estimado sem solar: ${fmtMoney(m.valor_sem_solar_estimado_rs)}`;

        const gBar = svgEl("g");
        const rectPaid = svgEl("rect", {
          x,
          y: yPaid,
          width: barW,
          height: Math.max(paidH, 0),
          rx: 3,
          class: "bar-paid",
        });
        const rectSaved = svgEl("rect", {
          x,
          y: ySaved,
          width: barW,
          height: Math.max(savedH, 0),
          rx: 3,
          class: "bar-solar",
        });
        const t = svgEl("title");
        t.textContent = tipText;
        gBar.append(t, rectPaid, rectSaved);
        bindChartTooltip(gBar, `${tipText}\nClique para abrir o PDF`);
        bindChartPdfClick(gBar, m.referencia);
        svg.appendChild(gBar);

        if (!isCompact) {
          const topLbl = svgEl("text", { x: cx, y: Math.max(18, ySaved - 6), "text-anchor": "middle", class: "chart-val-solar" });
          topLbl.textContent = `-${fmtMoney(saved)}`;
          svg.appendChild(topLbl);

          if (paidH >= 18) {
            const inLbl = svgEl("text", { x: cx, y: yPaid + paidH / 2 + 4, "text-anchor": "middle", class: "chart-val-inner" });
            inLbl.textContent = fmtMoney(paid);
            svg.appendChild(inLbl);
          }
        }
      }

      const xLbl = svgEl("text", { x: cx, y: height - (isCompact ? 14 : 22), "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = formatAxisTick(m.referencia, isCompact);
      svg.appendChild(xLbl);

      if (!isCompact && !isMultiUc && !isSavingsOnly && m.has_data !== false) {
        const pctLbl = svgEl("text", { x: cx, y: height - 7, "text-anchor": "middle", class: "chart-axis-sub" });
        pctLbl.textContent = `-${fmtNum.format(m.economia_pct || 0)}%`;
        svg.appendChild(pctLbl);
      }
    });

    let legend;
    if (isMultiUc) {
      const extras = missingCount > 0 ? [{ swatchClass: "swatch-empty", label: "Mês sem fatura" }] : [];
      legend = buildUcLegendElement(activeUcs, ucColors, ucLabels, extras);
    } else {
      legend = document.createElement("div");
      legend.className = "chart-legend";
      legend.innerHTML =
        (isSavingsOnly ? "" : '<span class="legend-item"><span class="swatch swatch-paid"></span>Valor pago</span>') +
        '<span class="legend-item"><span class="swatch swatch-solar"></span>Economia solar (desconto GD)</span>' +
        (missingCount > 0 ? '<span class="legend-item"><span class="swatch swatch-empty"></span>Mês sem fatura</span>' : "");
    }
    dEls.chartMoneyHost.append(svg, legend);
    dEls.chartMoneyCaption.textContent =
      (isMultiUc
        ? `${isSavingsOnly ? "Economia solar" : "Valor pago"} empilhado por UC (${activeUcs.length} UCs em cores distintas) de ${series[0].referencia} a ${series[series.length - 1].referencia}.`
        : `Linha cronológica contínua de ${series.length} mês(es) (${series[0].referencia} a ${series[series.length - 1].referencia}): ${withDataCount} com dados` +
          (missingCount > 0 ? ` e ${missingCount} sem fatura.` : ".")) +
      " Clique em qualquer barra para abrir o PDF.";
    scrollChartToEnd(dEls.chartMoneyHost, isCompact);
  } else {
    const maxVal = Math.max(...series.map((m) => m.economia_acumulada_rs || 0), 1) * 1.15;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = fmtBRL.format(val);
      svg.appendChild(lbl);
    }

    const stepX = series.length > 1 ? plotW / (series.length - 1) : 0;
    drawYearDividers(
      svg,
      series.map((m) => m.referencia),
      (idx) => (series.length === 1 ? pad.left + plotW / 2 : pad.left + stepX * idx),
      pad,
      plotH
    );

    const pts = series.map((m, idx) => {
      const x = series.length === 1 ? pad.left + plotW / 2 : pad.left + stepX * idx;
      const y = pad.top + plotH - ((m.economia_acumulada_rs || 0) / maxVal) * plotH;
      return { x, y, m, idx };
    });

    if (pts.length > 1) {
      const areaD =
        `M ${pts[0].x} ${pad.top + plotH} ` +
        pts.map((p) => `L ${p.x} ${p.y}`).join(" ") +
        ` L ${pts[pts.length - 1].x} ${pad.top + plotH} Z`;
      svg.appendChild(svgEl("path", { d: areaD, class: "area-solar" }));

      const lineD = pts.map((p, idx) => `${idx === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
      svg.appendChild(svgEl("path", { d: lineD, class: "line-solar", fill: "none" }));
    }

    for (const p of pts) {
      const hasData = p.m.has_data !== false;
      const dot = svgEl("circle", {
        cx: p.x,
        cy: p.y,
        r: hasData ? (isCompact ? 4 : 5.5) : 2.5,
        class: hasData ? "dot-solar" : "bar-empty",
      });
      const tipText = hasData
        ? `${p.m.referencia} (${fmtRef(p.m.referencia)})\nAcumulado: ${fmtMoney(p.m.economia_acumulada_rs)}\nNo mês: +${fmtMoney(p.m.desconto_solar_rs)}`
        : `${p.m.referencia} (${fmtRef(p.m.referencia)})\nSem fatura no mês · Acumulado mantido em ${fmtMoney(p.m.economia_acumulada_rs)}`;
      const title = svgEl("title");
      title.textContent = tipText;
      dot.appendChild(title);
      bindChartTooltip(dot, hasData ? `${tipText}\nClique para abrir o PDF` : tipText);
      if (hasData) bindChartPdfClick(dot, p.m.referencia);
      svg.appendChild(dot);

      if (!isCompact || p.idx === pts.length - 1) {
        const vLbl = svgEl("text", {
          x: p.idx === pts.length - 1 && isCompact ? p.x - 4 : p.x,
          y: p.y - 10,
          "text-anchor": p.idx === pts.length - 1 && isCompact ? "end" : "middle",
          class: "chart-val-solar",
        });
        vLbl.textContent = fmtMoney(p.m.economia_acumulada_rs);
        svg.appendChild(vLbl);
      }

      const xLbl = svgEl("text", { x: p.x, y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = formatAxisTick(p.m.referencia, isCompact);
      svg.appendChild(xLbl);
    }

    dEls.chartMoneyHost.appendChild(svg);
    dEls.chartMoneyCaption.textContent = `Economia solar acumulada (${series[0].referencia} a ${series[series.length - 1].referencia}): total de ${fmtMoney(series[series.length - 1].economia_acumulada_rs)}.`;
    scrollChartToEnd(dEls.chartMoneyHost, isCompact);
  }
}

function renderEnergyChart(chartSeries, consumptionAnalysis) {
  dEls.chartEnergyHost.replaceChildren();
  hideTooltip();

  const height = 295;
  const pad = { top: 36, right: 24, bottom: 44, left: 68 };
  const { ucs: activeUcs, colorMap: ucColors, labelMap: ucLabels } = getActiveUcVisuals(dashState.payload);
  const isMultiUc = activeUcs.length > 1;

  if (dashState.energyMode === "gd") {
    const series = chartSeries || [];
    if (series.length === 0) return;

    const isCompact = series.length > 14;
    const slotTarget = isCompact ? 38 : 64;
    const width = isCompact ? Math.max(880, pad.left + pad.right + series.length * slotTarget) : 880;
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const maxVal =
      Math.max(
        ...series.flatMap((m) => (m.has_data !== false ? [m.consumo_kwh || 0, m.energia_compensada_kwh || 0] : [0])),
        1
      ) * 1.18;

    const svg = svgEl("svg", {
      viewBox: `0 0 ${width} ${height}`,
      role: "img",
      "aria-label": "Gráfico de consumo em kWh por unidade comparado à energia compensada por geração distribuída",
      class: "chart-svg",
    });
    if (isCompact) svg.style.minInlineSize = `${width}px`;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = `${Math.round(val)} kWh`;
      svg.appendChild(lbl);
    }

    const slotW = plotW / series.length;
    const gap = isCompact ? 3 : 6;
    const barW = isMultiUc
      ? isCompact
        ? Math.min(26, Math.max(12, slotW * 0.68))
        : Math.min(54, Math.max(20, slotW * 0.56))
      : isCompact
        ? Math.min(13, Math.max(6, (slotW * 0.72 - gap) / 2))
        : Math.min(44, Math.max(14, slotW * 0.28));

    drawYearDividers(
      svg,
      series.map((m) => m.referencia),
      (idx) => pad.left + slotW * idx,
      pad,
      plotH
    );

    const missingCount = series.filter((m) => m.has_data === false).length;

    series.forEach((m, idx) => {
      const cx = pad.left + slotW * idx + slotW / 2;

      if (m.has_data === false) {
        const emptyW = isMultiUc ? barW : barW * 2 + gap;
        const rectEmpty = svgEl("rect", {
          x: cx - emptyW / 2,
          y: pad.top + plotH - 12,
          width: emptyW,
          height: 12,
          rx: 2,
          class: "bar-empty",
        });
        const tipText = `${m.referencia} (${fmtRef(m.referencia)})\nSem fatura registrada neste período`;
        const t = svgEl("title");
        t.textContent = tipText;
        rectEmpty.appendChild(t);
        bindChartTooltip(rectEmpty, tipText);
        svg.appendChild(rectEmpty);
      } else if (isMultiUc) {
        const byUc = m.by_uc || {};
        const x = cx - barW / 2;
        const gBar = svgEl("g");
        let yCursor = pad.top + plotH;
        const ucLines = [];
        for (const uKey of activeUcs) {
          const uData = byUc[uKey];
          const cU = uData ? Number(uData.consumo_kwh || 0) : 0;
          if (cU <= 0) continue;
          const segH = (cU / maxVal) * plotH;
          yCursor -= segH;
          gBar.appendChild(
            svgEl("rect", {
              x,
              y: yCursor,
              width: barW,
              height: Math.max(segH, 1),
              rx: 1.5,
              fill: ucColors.get(uKey),
            })
          );
          const compU = uData ? Number(uData.energia_compensada_kwh || 0) : 0;
          ucLines.push(`${ucLabels.get(uKey)}: ${fmtKwh(cU)} (GD: ${fmtKwh(compU)})`);
        }
        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)})\n` +
          `Consumo total: ${fmtKwh(m.consumo_kwh)}\n` +
          `Compensado GD: ${fmtKwh(m.energia_compensada_kwh)} (${fmtPct(m.taxa_compensacao_pct)})\n` +
          (ucLines.length > 0 ? `${ucLines.join("\n")}\n` : "") +
          "Clique para abrir o PDF";
        const t = svgEl("title");
        t.textContent = tipText;
        gBar.appendChild(t);
        bindChartTooltip(gBar, tipText);
        bindChartPdfClick(gBar, m.referencia);
        svg.appendChild(gBar);

        if (!isCompact && (m.consumo_kwh || 0) > 0) {
          const l1 = svgEl("text", { x: cx, y: Math.max(18, yCursor - 5), "text-anchor": "middle", class: "chart-axis-sub" });
          l1.textContent = String(Math.round(m.consumo_kwh));
          svg.appendChild(l1);
        }
      } else {
        const cVal = m.consumo_kwh || 0;
        const gVal = m.energia_compensada_kwh || 0;
        const cH = (cVal / maxVal) * plotH;
        const gH = (gVal / maxVal) * plotH;

        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)})\n` +
          `Consumo: ${fmtKwh(cVal)}\n` +
          `Compensado GD: ${fmtKwh(gVal)} (${fmtPct(m.taxa_compensacao_pct)})`;

        const gPair = svgEl("g");
        const r1 = svgEl("rect", {
          x: cx - barW - gap / 2,
          y: pad.top + plotH - cH,
          width: barW,
          height: cH,
          rx: 2.5,
          class: "bar-consumption",
        });
        const r2 = svgEl("rect", {
          x: cx + gap / 2,
          y: pad.top + plotH - gH,
          width: barW,
          height: gH,
          rx: 2.5,
          class: "bar-solar",
        });
        const t = svgEl("title");
        t.textContent = tipText;
        gPair.append(t, r1, r2);
        bindChartTooltip(gPair, `${tipText}\nClique para abrir o PDF`);
        bindChartPdfClick(gPair, m.referencia);
        svg.appendChild(gPair);

        if (!isCompact) {
          const l1 = svgEl("text", { x: cx - barW / 2 - gap / 2, y: pad.top + plotH - cH - 5, "text-anchor": "middle", class: "chart-axis-sub" });
          l1.textContent = String(Math.round(cVal));
          svg.appendChild(l1);

          const l2 = svgEl("text", { x: cx + barW / 2 + gap / 2, y: pad.top + plotH - gH - 5, "text-anchor": "middle", class: "chart-val-solar" });
          l2.textContent = String(Math.round(gVal));
          svg.appendChild(l2);
        }
      }

      const xLbl = svgEl("text", { x: cx, y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = formatAxisTick(m.referencia, isCompact);
      svg.appendChild(xLbl);
    });

    let legend;
    if (isMultiUc) {
      const extras = missingCount > 0 ? [{ swatchClass: "swatch-empty", label: "Mês sem fatura" }] : [];
      legend = buildUcLegendElement(activeUcs, ucColors, ucLabels, extras);
    } else {
      legend = document.createElement("div");
      legend.className = "chart-legend";
      legend.innerHTML =
        '<span class="legend-item"><span class="swatch swatch-consumption"></span>Consumo medido (kWh)</span>' +
        '<span class="legend-item"><span class="swatch swatch-solar"></span>Energia compensada GD (kWh)</span>' +
        (missingCount > 0 ? '<span class="legend-item"><span class="swatch swatch-empty"></span>Mês sem fatura</span>' : "");
    }
    dEls.chartEnergyHost.append(svg, legend);
    dEls.chartEnergyCaption.textContent = isMultiUc
      ? `Consumo empilhado por UC (${activeUcs.length} UCs em cores distintas) de ${series[0].referencia} a ${series[series.length - 1].referencia}. Passe o mouse para ver consumo e compensação GD por unidade.`
      : `Consumo versus compensação GD em ${series.length} período(s) cronológico(s) (${series[0].referencia} a ${series[series.length - 1].referencia}).`;
    scrollChartToEnd(dEls.chartEnergyHost, isCompact);
  } else {
    const timeline = consumptionAnalysis?.timeline_rows || [];
    const proj = consumptionAnalysis?.next_month_projection || null;
    if (timeline.length === 0) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "Nenhum histórico mensal encontrado nas faturas.";
      dEls.chartEnergyHost.appendChild(p);
      return;
    }

    const plotItems = timeline.map((r) => ({ ...r, isProjection: false }));
    const appendProjBar = Boolean(proj && !plotItems.some((r) => r.referencia === proj.proximo_mes));
    if (appendProjBar) {
      plotItems.push({
        referencia: proj.proximo_mes,
        has_data: true,
        consumo_kwh: proj.consumo_esperado_kwh,
        consumo_por_uc: {},
        media_movel_3m_kwh: null,
        isProjection: true,
      });
    }

    const isCompact = plotItems.length > 14;
    const slotTarget = isCompact ? 34 : 56;
    const width = isCompact ? Math.max(880, pad.left + pad.right + plotItems.length * slotTarget) : 880;
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const nonNullCons = timeline.map((h) => h.consumo_kwh).filter((v) => v !== null && v !== undefined);
    const maxVal = Math.max(...plotItems.map((h) => h.consumo_kwh || 0), 1) * 1.18;
    const avgVal = nonNullCons.length > 0 ? nonNullCons.reduce((a, b) => a + b, 0) / nonNullCons.length : 0;

    const svg = svgEl("svg", {
      viewBox: `0 0 ${width} ${height}`,
      role: "img",
      "aria-label": `Histórico cronológico contínuo de consumo por UC com média móvel e projeção`,
      class: "chart-svg",
    });
    if (isCompact) svg.style.minInlineSize = `${width}px`;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = `${Math.round(val)} kWh`;
      svg.appendChild(lbl);
    }

    const slotW = plotW / plotItems.length;
    const barW = isCompact
      ? Math.min(24, Math.max(11, slotW * 0.64))
      : Math.min(36, Math.max(14, slotW * 0.62));

    drawYearDividers(
      svg,
      plotItems.map((h) => h.referencia),
      (idx) => pad.left + slotW * idx,
      pad,
      plotH
    );

    const ma3Points = [];

    plotItems.forEach((h, idx) => {
      const cx = pad.left + slotW * idx + slotW / 2;
      const hVal = h.consumo_kwh;

      if (hVal === null || hVal === undefined) {
        const rectEmpty = svgEl("rect", {
          x: cx - barW / 2,
          y: pad.top + plotH - 12,
          width: barW,
          height: 12,
          rx: 2,
          class: "bar-empty",
        });
        const tipText = `${h.referencia} (${fmtRef(h.referencia)})\nSem dados de consumo neste mês`;
        const t = svgEl("title");
        t.textContent = tipText;
        rectEmpty.appendChild(t);
        bindChartTooltip(rectEmpty, tipText);
        svg.appendChild(rectEmpty);
      } else if (isMultiUc && !h.isProjection && h.consumo_por_uc && Object.keys(h.consumo_por_uc).length > 0) {
        const x = cx - barW / 2;
        const gBar = svgEl("g");
        let yCursor = pad.top + plotH;
        const ucLines = [];
        for (const uKey of activeUcs) {
          const v = Number(h.consumo_por_uc[uKey] || 0);
          if (v <= 0) continue;
          const segH = (v / maxVal) * plotH;
          yCursor -= segH;
          gBar.appendChild(
            svgEl("rect", {
              x,
              y: yCursor,
              width: barW,
              height: Math.max(segH, 1),
              rx: 1.5,
              fill: ucColors.get(uKey),
            })
          );
          ucLines.push(`${ucLabels.get(uKey)}: ${fmtKwh(v)}`);
        }
        const hasPdf = getInvoicesForRef(h.referencia).length > 0;
        const tipText =
          `${h.referencia} (${fmtRef(h.referencia)})\nConsumo total: ${fmtKwh(hVal)}` +
          (h.media_movel_3m_kwh !== null ? `\nMédia móvel 3M: ${fmtKwh(h.media_movel_3m_kwh)}` : "") +
          (ucLines.length > 0 ? `\n${ucLines.join("\n")}` : "") +
          (hasPdf ? "\nClique para abrir o PDF" : "");
        const title = svgEl("title");
        title.textContent = tipText;
        gBar.appendChild(title);
        bindChartTooltip(gBar, tipText);
        if (hasPdf) bindChartPdfClick(gBar, h.referencia);
        svg.appendChild(gBar);

        if (!isCompact) {
          const vLbl = svgEl("text", { x: cx, y: Math.max(18, yCursor - 5), "text-anchor": "middle", class: "chart-axis-sub" });
          vLbl.textContent = String(Math.round(hVal));
          svg.appendChild(vLbl);
        }

        if (h.media_movel_3m_kwh !== null) {
          ma3Points.push({ x: cx, y: pad.top + plotH - (h.media_movel_3m_kwh / maxVal) * plotH });
        }
      } else {
        const bH = (hVal / maxVal) * plotH;
        const rect = svgEl("rect", {
          x: cx - barW / 2,
          y: pad.top + plotH - bH,
          width: barW,
          height: bH,
          rx: 3,
          class: h.isProjection ? "bar-projected" : "bar-consumption",
        });
        const tipText = h.isProjection
          ? `Projeção ${h.referencia} (${fmtRef(h.referencia)})\nEsperado: ${fmtKwh(hVal)}\nFaixa: ${fmtKwh(proj.faixa_min_kwh)} a ${fmtKwh(proj.faixa_max_kwh)}`
          : `${h.referencia} (${fmtRef(h.referencia)})\nConsumo: ${fmtKwh(hVal)}` +
            (h.media_movel_3m_kwh !== null ? `\nMédia móvel 3M: ${fmtKwh(h.media_movel_3m_kwh)}` : "") +
            (h.variacao_yoy_pct !== null ? `\nΔ Ano anterior: ${fmtSigned(h.variacao_yoy_pct, (v) => `${fmtNum.format(v)}%`)}` : "") +
            (h.is_parcial ? `\n(Parcial: ${h.qtd_ucs} UC(s) faturadas)` : "");
        const title = svgEl("title");
        title.textContent = tipText;
        rect.appendChild(title);
        const hasPdf = !h.isProjection && getInvoicesForRef(h.referencia).length > 0;
        bindChartTooltip(rect, hasPdf ? `${tipText}\nClique para abrir o PDF` : tipText);
        if (hasPdf) bindChartPdfClick(rect, h.referencia);
        svg.appendChild(rect);

        if (!isCompact || h.isProjection) {
          const vLbl = svgEl("text", {
            x: cx,
            y: pad.top + plotH - bH - 5,
            "text-anchor": "middle",
            class: h.isProjection ? "chart-val-solar" : "chart-axis-sub",
          });
          vLbl.textContent = h.isProjection ? `~${Math.round(hVal)}` : String(Math.round(hVal));
          svg.appendChild(vLbl);
        }

        if (!h.isProjection && h.media_movel_3m_kwh !== null) {
          ma3Points.push({
            x: cx,
            y: pad.top + plotH - (h.media_movel_3m_kwh / maxVal) * plotH,
          });
        }
      }

      const xLbl = svgEl("text", { x: cx, y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = h.isProjection ? `${formatAxisTick(h.referencia, true)}*` : formatAxisTick(h.referencia, isCompact);
      svg.appendChild(xLbl);
    });

    if (ma3Points.length > 1) {
      const maPath = ma3Points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
      svg.appendChild(svgEl("path", { d: maPath, class: "line-ma3", fill: "none" }));
    }

    let legend;
    if (isMultiUc) {
      const extras = [{ swatchClass: "swatch-ma3", label: "Média móvel 3M" }];
      if (appendProjBar) extras.push({ swatchClass: "swatch-projected", label: "Projeção próximo mês" });
      legend = buildUcLegendElement(activeUcs, ucColors, ucLabels, extras);
    } else {
      legend = document.createElement("div");
      legend.className = "chart-legend";
      legend.innerHTML =
        '<span class="legend-item"><span class="swatch swatch-consumption"></span>Consumo mensal (kWh)</span>' +
        '<span class="legend-item"><span class="swatch swatch-ma3"></span>Média móvel 3M (tendência)</span>' +
        (appendProjBar ? '<span class="legend-item"><span class="swatch swatch-projected"></span>Projeção próximo mês</span>' : "");
    }
    dEls.chartEnergyHost.append(svg, legend);
    dEls.chartEnergyCaption.textContent =
      `Série cronológica contínua de ${timeline.length} meses (${timeline[0].referencia} a ${timeline[timeline.length - 1].referencia}), média geral de ${fmtNum.format(avgVal)} kWh/mês.` +
      (appendProjBar ? ` Última barra tracejada (*) = projeção para ${proj.proximo_mes}.` : "");
    scrollChartToEnd(dEls.chartEnergyHost, isCompact);
  }
}

function renderUcLineChart(payload) {
  dEls.chartUcLinesHost.replaceChildren();
  dEls.chartUcLinesLegend.replaceChildren();
  hideTooltip();

  const { ucs, colorMap, labelMap } = getActiveUcVisuals(payload);
  if (ucs.length === 0) {
    dEls.chartUcLinesSection.hidden = true;
    return;
  }

  const metric = dashState.lineMetric;
  const metricConfigs = {
    consumo_kwh: { label: "Consumo mensal (kWh)", fmt: fmtKwh, axisFmt: (v) => `${Math.round(v)} kWh` },
    valor_total: { label: "Valor pago (R$)", fmt: fmtMoney, axisFmt: (v) => fmtBRL.format(v) },
    desconto_solar_rs: { label: "Economia solar (R$)", fmt: fmtMoney, axisFmt: (v) => fmtBRL.format(v) },
    saldo_creditos_kwh: { label: "Saldo de créditos (kWh)", fmt: fmtKwh, axisFmt: (v) => `${Math.round(v)} kWh` },
  };
  const mCfg = metricConfigs[metric] || metricConfigs.consumo_kwh;

  // Constrói timeline contínua e mapa (ref -> uc -> valor) conforme a métrica
  let refs = [];
  const valMap = new Map(); // ref -> Map<uc, number>
  if (metric === "consumo_kwh") {
    const rows = payload?.consumption_analysis?.timeline_rows || [];
    refs = rows.map((r) => r.referencia);
    for (const r of rows) {
      const m = new Map();
      for (const [u, v] of Object.entries(r.consumo_por_uc || {})) {
        if (v !== null && v !== undefined) m.set(u, Number(v));
      }
      valMap.set(r.referencia, m);
    }
  } else if (metric === "saldo_creditos_kwh") {
    const rows = payload?.credits_analysis?.balance_timeline || [];
    refs = rows.map((r) => r.referencia);
    for (const r of rows) {
      const m = new Map();
      for (const [u, v] of Object.entries(r.saldos_por_uc || {})) {
        if (v !== null && v !== undefined) m.set(u, Number(v));
      }
      valMap.set(r.referencia, m);
    }
  } else {
    const rows = payload?.chart_monthly_series || [];
    refs = rows.map((r) => r.referencia);
    for (const r of rows) {
      const m = new Map();
      for (const [u, data] of Object.entries(r.by_uc || {})) {
        if (data && data[metric] !== null && data[metric] !== undefined) {
          m.set(u, Number(data[metric]));
        }
      }
      valMap.set(r.referencia, m);
    }
  }

  if (refs.length === 0) {
    dEls.chartUcLinesSection.hidden = true;
    return;
  }
  dEls.chartUcLinesSection.hidden = false;

  const visibleUcs = ucs.filter((u) => !dashState.hiddenLineUcs.has(u));
  let maxVal = 1;
  for (const ref of refs) {
    const m = valMap.get(ref);
    if (!m) continue;
    for (const u of visibleUcs) {
      const v = m.get(u);
      if (v !== undefined && v > maxVal) maxVal = v;
    }
  }
  maxVal *= 1.15;

  const isCompact = refs.length > 14;
  const height = 310;
  const pad = { top: 36, right: 26, bottom: 42, left: 78 };
  const slotTarget = isCompact ? 34 : 58;
  const width = isCompact ? Math.max(880, pad.left + pad.right + refs.length * slotTarget) : 880;
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": `Gráfico de linhas comparando ${mCfg.label} por UC no período`,
    class: "chart-svg",
  });
  if (isCompact) svg.style.minInlineSize = `${width}px`;

  for (let i = 0; i <= 4; i++) {
    const val = (maxVal / 4) * i;
    const y = pad.top + plotH - (val / maxVal) * plotH;
    svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
    const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
    lbl.textContent = mCfg.axisFmt(val);
    svg.appendChild(lbl);
  }

  const stepX = refs.length > 1 ? plotW / (refs.length - 1) : 0;
  const getX = (idx) => (refs.length === 1 ? pad.left + plotW / 2 : pad.left + stepX * idx);

  drawYearDividers(svg, refs, getX, pad, plotH);

  // Eixo X
  refs.forEach((ref, idx) => {
    const xLbl = svgEl("text", { x: getX(idx), y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
    xLbl.textContent = formatAxisTick(ref, isCompact);
    svg.appendChild(xLbl);
  });

  // Desenha uma linha por UC visível (quebra o traço onde não há dado para a UC naquele mês)
  for (const u of visibleUcs) {
    const color = colorMap.get(u);
    let dPath = "";
    let penDown = false;
    const pts = [];

    refs.forEach((ref, idx) => {
      const v = valMap.get(ref)?.get(u);
      if (v === undefined) {
        penDown = false;
        return;
      }
      const x = getX(idx);
      const y = pad.top + plotH - (v / maxVal) * plotH;
      dPath += `${penDown ? "L" : "M"} ${x} ${y} `;
      penDown = true;
      pts.push({ x, y, ref, v });
    });

    if (dPath) {
      svg.appendChild(svgEl("path", { d: dPath.trim(), stroke: color, class: "uc-line-path" }));
    }

    for (const pt of pts) {
      const dot = svgEl("circle", {
        cx: pt.x,
        cy: pt.y,
        r: isCompact ? 3.5 : 4.5,
        fill: color,
        class: "uc-line-dot",
      });
      const monthVals = visibleUcs
        .map((ou) => {
          const ov = valMap.get(pt.ref)?.get(ou);
          return ov !== undefined ? `${labelMap.get(ou)}: ${mCfg.fmt(ov)}` : null;
        })
        .filter(Boolean);
      const hasPdf = getInvoicesForRef(pt.ref).length > 0;
      const tipText =
        `${pt.ref} (${fmtRef(pt.ref)}) — ${mCfg.label}\n` +
        monthVals.join("\n") +
        (hasPdf ? "\nClique para abrir o PDF" : "");
      const title = svgEl("title");
      title.textContent = tipText;
      dot.appendChild(title);
      bindChartTooltip(dot, tipText);
      if (hasPdf) bindChartPdfClick(dot, pt.ref);
      svg.appendChild(dot);
    }
  }

  dEls.chartUcLinesHost.appendChild(svg);

  // Legenda interativa (clique para exibir/ocultar cada UC)
  for (const u of ucs) {
    const btn = document.createElement("button");
    btn.type = "button";
    const isHidden = dashState.hiddenLineUcs.has(u);
    btn.className = `legend-toggle-btn${isHidden ? " is-hidden-series" : ""}`;
    btn.setAttribute("aria-pressed", String(!isHidden));
    const sw = document.createElement("span");
    sw.className = "swatch";
    sw.style.background = colorMap.get(u);
    const lbl = document.createElement("span");
    lbl.textContent = labelMap.get(u) || `UC ${u}`;
    btn.append(sw, lbl);
    btn.addEventListener("click", () => {
      if (dashState.hiddenLineUcs.has(u)) {
        dashState.hiddenLineUcs.delete(u);
      } else if (visibleUcs.length > 1) {
        dashState.hiddenLineUcs.add(u);
      }
      renderUcLineChart(dashState.payload);
    });
    dEls.chartUcLinesLegend.appendChild(btn);
  }

  dEls.chartUcLinesCaption.textContent =
    `${mCfg.label} para ${visibleUcs.length} de ${ucs.length} UC(s) de ${refs[0]} a ${refs[refs.length - 1]}. Clique nos pontos para abrir o PDF do mês.`;
  scrollChartToEnd(dEls.chartUcLinesHost, isCompact);
}

function populateMissingUcFilter(missingList) {
  const prev = dEls.missingFilterUc.value || "all";
  const ucs = Array.from(new Set(missingList.map((m) => m.uc).filter(Boolean)));
  dEls.missingFilterUc.replaceChildren();
  const optAll = document.createElement("option");
  optAll.value = "all";
  optAll.textContent = `Todas as UCs (${missingList.length})`;
  dEls.missingFilterUc.appendChild(optAll);
  for (const u of ucs) {
    const count = missingList.filter((m) => m.uc === u).length;
    const item = missingList.find((m) => m.uc === u);
    const opt = document.createElement("option");
    opt.value = u;
    opt.textContent = `${item?.is_geradora ? "★ " : ""}UC ${u} (${count})`;
    dEls.missingFilterUc.appendChild(opt);
  }
  dEls.missingFilterUc.value = ucs.includes(prev) ? prev : "all";
}

function renderMissingInvoicesTable() {
  const allMissing = dashState.payload?.missing_invoices || [];
  dEls.missingInvoicesSection.hidden = false;

  const ucFilter = dEls.missingFilterUc.value || "all";
  const filtered = ucFilter === "all" ? allMissing : allMissing.filter((m) => m.uc === ucFilter);

  dEls.missingInvoicesSummary.textContent =
    filtered.length > 0
      ? `${filtered.length} fatura(s) ausente(s) para baixar e carregar no período selecionado.`
      : "Nenhuma fatura ausente no período selecionado.";

  dEls.missingInvoicesTbody.replaceChildren();
  if (filtered.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 3;
    td.className = "empty-cell";
    td.textContent = "Todos os meses do período selecionado já estão carregados.";
    tr.appendChild(td);
    dEls.missingInvoicesTbody.appendChild(tr);
    return;
  }

  for (const item of filtered) {
    const tr = document.createElement("tr");
    if (item.is_geradora) tr.classList.add("row-generator");

    const thUc = document.createElement("th");
    thUc.scope = "row";
    thUc.appendChild(createUcBadge(item.uc, item.is_geradora, item.apelido));

    const tdAddr = document.createElement("td");
    tdAddr.textContent = item.endereco || "—";

    const tdRef = document.createElement("td");
    tdRef.className = "text-strong";
    tdRef.textContent = `${item.referencia} (${item.referencia_br})`;

    tr.append(thUc, tdAddr, tdRef);
    dEls.missingInvoicesTbody.appendChild(tr);
  }
}

function createTrendBadge(tendencia, pct = null) {
  const span = document.createElement("span");
  const pctStr = pct !== null && pct !== undefined ? ` (${fmtSigned(pct, (v) => `${fmtNum.format(v)}%`)})` : "";
  if (tendencia === "alta") {
    span.className = "badge badge-trend-up";
    span.textContent = `↑ Em alta${pctStr}`;
  } else if (tendencia === "queda") {
    span.className = "badge badge-trend-down";
    span.textContent = `↓ Em queda${pctStr}`;
  } else if (tendencia === "estavel") {
    span.className = "badge badge-trend-flat";
    span.textContent = `→ Estável${pctStr}`;
  } else if (tendencia === "projecao") {
    span.className = "badge badge-projected";
    span.textContent = "✦ Projeção";
  } else {
    span.className = "badge badge-neutral";
    span.textContent = "Sem dados";
  }
  return span;
}

function renderConsumptionAnalysis(analysis) {
  if (!analysis || !analysis.timeline_rows || analysis.timeline_rows.length === 0) {
    dEls.consumptionAnalysisSection.hidden = true;
    return;
  }
  dEls.consumptionAnalysisSection.hidden = false;

  const trend = analysis.trend_summary || {};
  const proj = analysis.next_month_projection || null;
  const matrix = analysis.year_month_matrix || [];
  const timeline = analysis.timeline_rows || [];

  dEls.consAnalysisSubtitle.textContent =
    `Período contínuo de ${analysis.min_ref} a ${analysis.max_ref} (${analysis.total_meses_periodo} meses: ${analysis.meses_com_dados} com dados e ${analysis.meses_sem_dados} sem dados).`;

  // Cards de destaque: Projeção e Tendências
  if (proj) {
    dEls.projKwhLabel.textContent = proj.is_fechamento_mes_parcial
      ? `Projeção fechamento (${proj.proximo_mes})`
      : `Projeção próximo mês (${proj.proximo_mes})`;
    dEls.projKwhVal.textContent = fmtKwh(proj.consumo_esperado_kwh);
    const vsPrevYear =
      proj.base_ano_anterior_kwh !== null
        ? ` · Ano ant.: ${fmtKwh(proj.base_ano_anterior_kwh)} (${fmtSigned(proj.delta_vs_ano_anterior_pct, (v) => `${fmtNum.format(v)}%`)})`
        : "";
    dEls.projKwhSub.textContent = `Faixa: ${fmtNum.format(proj.faixa_min_kwh)}–${fmtNum.format(proj.faixa_max_kwh)} kWh${vsPrevYear}`;

    dEls.projMoneyVal.textContent = proj.valor_pago_estimado_rs !== null ? fmtMoney(proj.valor_pago_estimado_rs) : "—";
    dEls.projMoneySub.textContent =
      proj.economia_solar_estimada_rs !== null
        ? `Economia solar est.: ${fmtMoney(proj.economia_solar_estimada_rs)} · Sem solar: ${fmtMoney(proj.valor_sem_solar_estimado_rs)}`
        : "Sem histórico financeiro recente para estimar valor em R$.";

    dEls.projExplanation.hidden = false;
    dEls.projExplanation.textContent = `Como calculamos ${proj.proximo_mes}: ${proj.explicacao}`;
  } else {
    dEls.projKwhLabel.textContent = "Projeção próximo mês";
    dEls.projKwhVal.textContent = "—";
    dEls.projKwhSub.textContent = "Histórico insuficiente para projetar.";
    dEls.projMoneyVal.textContent = "—";
    dEls.projMoneySub.textContent = "—";
    dEls.projExplanation.hidden = true;
  }

  // Tendência recente
  const trendLabelMap = {
    alta: "↑ Em alta",
    queda: "↓ Em queda",
    estavel: "→ Estável",
    insuficiente: "Dados insuficientes",
  };
  dEls.trendMainVal.textContent = trendLabelMap[trend.tendencia_geral] || "—";
  dEls.trendMainVal.className =
    trend.tendencia_geral === "alta"
      ? "kpi-value text-generator"
      : trend.tendencia_geral === "queda"
        ? "kpi-value text-solar"
        : "kpi-value";
  const slopeTxt =
    trend.inclinacao_kwh_mes !== null && trend.inclinacao_kwh_mes !== undefined
      ? ` · Inclinação: ${fmtSigned(trend.inclinacao_kwh_mes, (v) => `${fmtNum.format(v)} kWh/mês`)}`
      : "";
  const var3mTxt =
    trend.variacao_3m_pct !== null && trend.variacao_3m_pct !== undefined
      ? ` (${fmtSigned(trend.variacao_3m_pct, (v) => `${fmtNum.format(v)}%`)})`
      : "";
  dEls.trendMainSub.textContent =
    trend.media_ultimos_3m_kwh !== null
      ? `Média 3M: ${fmtKwh(trend.media_ultimos_3m_kwh)} vs ${fmtKwh(trend.media_3m_anteriores_kwh)}${var3mTxt}${slopeTxt}`
      : "Aguardando mais meses de consumo.";

  // Comparativo anual (YoY)
  if (trend.yoy_ano_atual) {
    const yoy = trend.yoy_ano_atual;
    dEls.trendYoyVal.textContent = fmtSigned(yoy.delta_pct, (v) => `${fmtNum.format(v)}%`);
    dEls.trendYoyVal.className =
      (yoy.delta_kwh || 0) <= 0 ? "kpi-value text-solar" : "kpi-value text-generator";
    dEls.trendYoySub.textContent =
      `${yoy.ano} × ${yoy.ano_anterior} (${yoy.meses_comparados} meses): ${fmtKwh(yoy.consumo_atual_kwh)} vs ${fmtKwh(yoy.consumo_anterior_kwh)} (${fmtSigned(yoy.delta_kwh, fmtKwh)})`;
  } else {
    dEls.trendYoyVal.textContent = "—";
    dEls.trendYoyVal.className = "kpi-value";
    dEls.trendYoySub.textContent = "Necessário histórico em pelo menos 2 anos para comparar.";
  }

  // 1. Renderiza Tabelão Matriz Ano × Mês
  dEls.consMatrixTbody.replaceChildren();
  const allMatrixVals = matrix
    .flatMap((row) => Object.values(row.meses || {}))
    .filter((v) => v !== null && v !== undefined);
  const minVal = allMatrixVals.length > 0 ? Math.min(...allMatrixVals) : 0;
  const maxVal = allMatrixVals.length > 0 ? Math.max(...allMatrixVals) : 1;
  const spanVal = Math.max(maxVal - minVal, 1);

  const partialSet = new Set(timeline.filter((r) => r.is_parcial).map((r) => r.referencia));
  const projYear = proj ? Number(proj.proximo_mes.split("-")[0]) : null;
  const projMonthKey = proj ? proj.proximo_mes.split("-")[1] : null;
  let projRenderedInMatrix = false;

  const renderMatrixRow = (row, isProjectedYearOnly = false) => {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = isProjectedYearOnly ? `${row.ano} (Proj.)` : String(row.ano);
    tr.appendChild(th);

    for (let m = 1; m <= 12; m++) {
      const mmKey = String(m).padStart(2, "0");
      const refKey = `${row.ano}-${mmKey}`;
      const td = document.createElement("td");
      const val = row.meses ? row.meses[mmKey] : null;
      const isProjCell = Boolean(proj && row.ano === projYear && mmKey === projMonthKey);

      if (isProjCell && (val === null || val === undefined || isProjectedYearOnly)) {
        projRenderedInMatrix = true;
        td.className = "matrix-cell-projected";
        td.textContent = `~${fmtNum.format(Math.round(proj.consumo_esperado_kwh))}`;
        td.title = `Projeção ${refKey}: ${fmtKwh(proj.consumo_esperado_kwh)} (faixa ${fmtKwh(proj.faixa_min_kwh)}–${fmtKwh(proj.faixa_max_kwh)})`;
      } else if (val === null || val === undefined) {
        td.className = "matrix-cell-empty";
        td.textContent = "—";
        td.title = `${refKey}: sem dados de consumo`;
      } else {
        const ratio = (val - minVal) / spanVal;
        const heatPct = Math.round(6 + ratio * 24);
        td.style.background = `color-mix(in srgb, #3b82f6 ${heatPct}%, var(--surface))`;
        const isPartial = partialSet.has(refKey);
        const ucsCount = row.qtd_ucs_por_mes ? row.qtd_ucs_por_mes[mmKey] : 0;

        if (isProjCell && proj.is_fechamento_mes_parcial) {
          projRenderedInMatrix = true;
          td.className = "matrix-cell-projected";
          td.textContent = `${fmtNum.format(Math.round(val))}* (~${fmtNum.format(Math.round(proj.consumo_esperado_kwh))})`;
          td.title = `${refKey}: ${fmtKwh(val)} faturado em ${ucsCount} UC(s); fechamento projetado em ${fmtKwh(proj.consumo_esperado_kwh)}`;
        } else {
          td.textContent = fmtNum.format(Math.round(val));
          if (isPartial) {
            td.classList.add("matrix-cell-partial");
            const mark = document.createElement("span");
            mark.className = "matrix-year-partial-mark";
            mark.textContent = "*";
            td.appendChild(mark);
            td.title = `${refKey}: ${fmtKwh(val)} (parcial — ${ucsCount} UC(s) faturadas)`;
          } else {
            td.title = `${refKey}: ${fmtKwh(val)}${ucsCount > 1 ? ` (${ucsCount} UCs)` : ""}`;
          }
        }
        const pdfsInMonth = getInvoicesForRef(refKey);
        if (pdfsInMonth.length > 0) {
          td.classList.add("matrix-cell-clickable");
          td.setAttribute("tabindex", "0");
          td.setAttribute("role", "button");
          td.title += ` · Clique para abrir PDF (${pdfsInMonth.length})`;
          td.addEventListener("click", () => openPdfForRef(refKey));
          td.addEventListener("keydown", (ev) => {
            if (ev.key === "Enter" || ev.key === " ") {
              ev.preventDefault();
              openPdfForRef(refKey);
            }
          });
        }
      }
      tr.appendChild(td);
    }

    const tdTotal = document.createElement("td");
    tdTotal.className = "text-strong";
    tdTotal.textContent = isProjectedYearOnly ? "—" : fmtNum.format(Math.round(row.total_kwh || 0));
    tr.appendChild(tdTotal);

    const tdMedia = document.createElement("td");
    tdMedia.textContent = !isProjectedYearOnly && row.media_mensal_kwh !== null ? fmtNum.format(Math.round(row.media_mensal_kwh)) : "—";
    tr.appendChild(tdMedia);

    const tdYoy = document.createElement("td");
    if (!isProjectedYearOnly && row.delta_ano_anterior_pct !== null && row.delta_ano_anterior_pct !== undefined) {
      const b = document.createElement("span");
      b.className = `badge ${(row.delta_ano_anterior_kwh || 0) <= 0 ? "badge-ok" : "badge-warn"}`;
      b.textContent = fmtSigned(row.delta_ano_anterior_pct, (v) => `${fmtNum.format(v)}%`);
      b.title = `Comparação de ${row.meses_comparados_yoy} mês(es) em comum com ${row.ano - 1}: ${fmtSigned(row.delta_ano_anterior_kwh, fmtKwh)}`;
      tdYoy.appendChild(b);
    } else {
      tdYoy.textContent = "—";
    }
    tr.appendChild(tdYoy);
    dEls.consMatrixTbody.appendChild(tr);
  };

  for (const row of matrix) {
    renderMatrixRow(row, false);
  }
  if (proj && !projRenderedInMatrix && projYear) {
    renderMatrixRow({ ano: projYear, meses: {}, qtd_ucs_por_mes: {} }, true);
  }

  const footnoteParts = [
    "Valores em kWh; cores mais intensas indicam maior consumo no período.",
    "Células tracejadas (~valor) indicam a projeção para o próximo mês.",
  ];
  if (partialSet.size > 0) {
    footnoteParts.push("Meses com asterisco (*) possuem faturas de apenas parte das UCs ativas.");
  }
  dEls.consMatrixFootnote.textContent = footnoteParts.join(" ");

  // 2. Renderiza Série Cronológica Contínua (todos os YYYY-MM em ordem exata, inclusive sem dados)
  dEls.consTimelineTbody.replaceChildren();
  for (const row of timeline) {
    const tr = document.createElement("tr");
    if (!row.has_data) tr.classList.add("row-empty-month");

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createRefPdfEl(row.referencia, `${row.referencia} (${fmtRef(row.referencia)})`));
    tr.appendChild(th);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    addCell(row.qtd_ucs > 0 ? `${row.qtd_ucs}${row.is_parcial ? "*" : ""}` : "0");
    addCell(row.consumo_kwh !== null ? fmtKwh(row.consumo_kwh) : "Sem dados", row.consumo_kwh !== null ? "text-strong" : "");
    addCell(row.media_movel_3m_kwh !== null ? fmtKwh(row.media_movel_3m_kwh) : "—");
    addCell(
      row.variacao_mom_kwh !== null
        ? `${fmtSigned(row.variacao_mom_kwh, fmtKwh)} (${fmtSigned(row.variacao_mom_pct, (v) => `${fmtNum.format(v)}%`)})`
        : "—"
    );
    addCell(row.mesmo_mes_ano_anterior_kwh !== null ? fmtKwh(row.mesmo_mes_ano_anterior_kwh) : "—");

    const tdYoy = document.createElement("td");
    if (row.variacao_yoy_kwh !== null) {
      const b = document.createElement("span");
      b.className = `badge ${row.variacao_yoy_kwh <= 0 ? "badge-ok" : "badge-warn"}`;
      b.textContent = `${fmtSigned(row.variacao_yoy_kwh, fmtKwh)} (${fmtSigned(row.variacao_yoy_pct, (v) => `${fmtNum.format(v)}%`)})`;
      tdYoy.appendChild(b);
    } else {
      tdYoy.textContent = "—";
    }
    tr.appendChild(tdYoy);

    const tdTrend = document.createElement("td");
    tdTrend.appendChild(createTrendBadge(row.tendencia));
    tr.appendChild(tdTrend);

    addCell(row.desconto_solar_rs !== null ? fmtMoney(row.desconto_solar_rs) : "—", row.desconto_solar_rs ? "text-solar" : "");
    addCell(row.valor_pago_rs !== null ? fmtMoney(row.valor_pago_rs) : "—");

    dEls.consTimelineTbody.appendChild(tr);
  }

  // Linha final da série contínua com a projeção do próximo mês
  if (proj) {
    const trP = document.createElement("tr");
    trP.className = "row-projected-month";
    const thP = document.createElement("th");
    thP.scope = "row";
    thP.textContent = `${proj.proximo_mes} (${fmtRef(proj.proximo_mes)})`;
    trP.appendChild(thP);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      trP.appendChild(td);
    };

    addCell("Prev.");
    addCell(`~${fmtKwh(proj.consumo_esperado_kwh)}`, "text-solar");
    addCell(proj.base_media_3m_kwh !== null ? fmtKwh(proj.base_media_3m_kwh) : "—");
    addCell(
      proj.delta_vs_media_3m_pct !== null
        ? `${fmtSigned(proj.delta_vs_media_3m_pct, (v) => `${fmtNum.format(v)}%`)} vs 3M`
        : "—"
    );
    addCell(proj.base_ano_anterior_kwh !== null ? fmtKwh(proj.base_ano_anterior_kwh) : "—");
    addCell(
      proj.delta_vs_ano_anterior_pct !== null
        ? fmtSigned(proj.delta_vs_ano_anterior_pct, (v) => `${fmtNum.format(v)}%`)
        : "—"
    );

    const tdT = document.createElement("td");
    tdT.appendChild(createTrendBadge("projecao"));
    trP.appendChild(tdT);

    addCell(proj.economia_solar_estimada_rs !== null ? `~${fmtMoney(proj.economia_solar_estimada_rs)}` : "—", "text-solar");
    addCell(proj.valor_pago_estimado_rs !== null ? `~${fmtMoney(proj.valor_pago_estimado_rs)}` : "—");
    dEls.consTimelineTbody.appendChild(trP);
  }
}

const CREDIT_UC_PALETTE = ["#f59e0b", "#14b8a6", "#3b82f6", "#a855f7", "#ec4899", "#06b6d4", "#84cc16"];

function createReserveStatusBadge(status) {
  const span = document.createElement("span");
  if (status === "alerta_expiracao") {
    span.className = "badge badge-error";
    span.textContent = "⛔ Expirando";
  } else if (status === "reserva_alta") {
    span.className = "badge badge-ok";
    span.textContent = "● Reserva alta";
  } else if (status === "reserva_moderada") {
    span.className = "badge badge-running";
    span.textContent = "◐ Reserva moderada";
  } else if (status === "reserva_baixa") {
    span.className = "badge badge-warn";
    span.textContent = "◔ Reserva baixa";
  } else {
    span.className = "badge badge-neutral";
    span.textContent = "○ Sem reserva";
  }
  return span;
}

function fmtAutonomia(meses) {
  if (meses === null || meses === undefined) return "—";
  if (meses <= 0) return "0 meses";
  if (meses < 1) return `${fmtNum.format(meses * 30)} dias`;
  return `${fmtNum.format(meses)} ${meses === 1 ? "mês" : "meses"}`;
}

function renderCreditsChart(credits) {
  dEls.chartCreditsHost.replaceChildren();
  hideTooltip();
  const timeline = credits?.balance_timeline || [];
  const perUc = credits?.per_uc || [];
  if (timeline.length === 0) return;

  const isCompact = timeline.length > 14;
  const height = 300;
  const pad = { top: 36, right: 24, bottom: 42, left: 74 };
  const slotTarget = isCompact ? 34 : 58;
  const width = isCompact ? Math.max(880, pad.left + pad.right + timeline.length * slotTarget) : 880;
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label":
      dashState.creditsChartMode === "balance"
        ? "Evolução mensal do saldo acumulado de créditos solares por unidade"
        : "Fluxo mensal de energia injetada e energia compensada em kWh",
    class: "chart-svg",
  });
  if (isCompact) svg.style.minInlineSize = `${width}px`;

  const slotW = plotW / timeline.length;
  drawYearDividers(
    svg,
    timeline.map((m) => m.referencia),
    (idx) => pad.left + slotW * idx,
    pad,
    plotH
  );

  if (dashState.creditsChartMode === "balance") {
    const ucOrder = perUc.map((u) => u.uc);
    const ucColorMap = new Map();
    ucOrder.forEach((ucKey, idx) => {
      ucColorMap.set(ucKey, CREDIT_UC_PALETTE[idx % CREDIT_UC_PALETTE.length]);
    });

    const maxVal = Math.max(...timeline.map((m) => m.saldo_total_kwh || 0), 1) * 1.15;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = `${Math.round(val)} kWh`;
      svg.appendChild(lbl);
    }

    const barW = isCompact
      ? Math.min(24, Math.max(11, slotW * 0.68))
      : Math.min(54, Math.max(20, slotW * 0.56));

    timeline.forEach((m, idx) => {
      const cx = pad.left + slotW * idx + slotW / 2;
      const x = cx - barW / 2;
      const saldos = m.saldos_por_uc || {};

      const breakdownLines = ucOrder
        .filter((u) => (saldos[u] || 0) > 0)
        .map((u) => {
          const info = perUc.find((p) => p.uc === u);
          const star = info?.is_geradora ? "★ " : "";
          return `${star}UC ${u}: ${fmtKwh(saldos[u])}`;
        });
      const tipText =
        `${m.referencia} (${fmtRef(m.referencia)})\n` +
        `Saldo total: ${fmtKwh(m.saldo_total_kwh)}` +
        (m.delta_saldo_total_kwh !== null ? ` (${fmtSigned(m.delta_saldo_total_kwh, fmtKwh)})` : "") +
        (breakdownLines.length > 0 ? `\n${breakdownLines.join("\n")}` : "\nSem reserva acumulada neste mês");

      const gBar = svgEl("g");
      let yCursor = pad.top + plotH;
      if ((m.saldo_total_kwh || 0) <= 0) {
        gBar.appendChild(
          svgEl("rect", {
            x,
            y: pad.top + plotH - 8,
            width: barW,
            height: 8,
            rx: 2,
            class: "bar-empty",
          })
        );
      } else {
        for (const uKey of ucOrder) {
          const v = saldos[uKey] || 0;
          if (v <= 0) continue;
          const segH = (v / maxVal) * plotH;
          yCursor -= segH;
          const seg = svgEl("rect", {
            x,
            y: yCursor,
            width: barW,
            height: Math.max(segH, 1),
            rx: 1.5,
            fill: ucColorMap.get(uKey),
          });
          gBar.appendChild(seg);
        }
      }

      const t = svgEl("title");
      t.textContent = tipText;
      gBar.appendChild(t);
      const hasPdf = getInvoicesForRef(m.referencia).length > 0;
      bindChartTooltip(gBar, hasPdf ? `${tipText}\nClique para abrir o PDF` : tipText);
      if (hasPdf) bindChartPdfClick(gBar, m.referencia);
      svg.appendChild(gBar);

      if (!isCompact && (m.saldo_total_kwh || 0) > 0) {
        const vLbl = svgEl("text", {
          x: cx,
          y: Math.max(18, yCursor - 5),
          "text-anchor": "middle",
          class: "chart-val-solar",
        });
        vLbl.textContent = String(Math.round(m.saldo_total_kwh));
        svg.appendChild(vLbl);
      }

      const xLbl = svgEl("text", { x: cx, y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = formatAxisTick(m.referencia, isCompact);
      svg.appendChild(xLbl);
    });

    const legend = document.createElement("div");
    legend.className = "chart-legend";
    for (const u of perUc) {
      const item = document.createElement("span");
      item.className = "legend-item";
      const sw = document.createElement("span");
      sw.className = "swatch";
      sw.style.background = ucColorMap.get(u.uc);
      const lbl = document.createElement("span");
      lbl.textContent = `${u.is_geradora ? "★ " : ""}UC ${u.uc}${u.apelido ? ` (${u.apelido})` : ""}`;
      item.append(sw, lbl);
      legend.appendChild(item);
    }

    dEls.chartCreditsHost.append(svg, legend);
    dEls.chartCreditsCaption.textContent =
      `Evolução empilhada do saldo acumulado de créditos em ${timeline.length} meses (${timeline[0].referencia} a ${timeline[timeline.length - 1].referencia}). Meses sem nova leitura mantêm o último saldo conhecido da unidade.`;
    scrollChartToEnd(dEls.chartCreditsHost, isCompact);
  } else {
    const maxVal =
      Math.max(
        ...timeline.flatMap((m) => [m.injetado_mes_kwh || 0, m.compensado_mes_kwh || 0]),
        1
      ) * 1.18;

    for (let i = 0; i <= 4; i++) {
      const val = (maxVal / 4) * i;
      const y = pad.top + plotH - (val / maxVal) * plotH;
      svg.appendChild(svgEl("line", { x1: pad.left, x2: width - pad.right, y1: y, y2: y, class: "chart-grid" }));
      const lbl = svgEl("text", { x: pad.left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-text" });
      lbl.textContent = `${Math.round(val)} kWh`;
      svg.appendChild(lbl);
    }

    const gap = isCompact ? 3 : 6;
    const barW = isCompact
      ? Math.min(12, Math.max(5.5, (slotW * 0.72 - gap) / 2))
      : Math.min(36, Math.max(12, slotW * 0.28));

    timeline.forEach((m, idx) => {
      const cx = pad.left + slotW * idx + slotW / 2;
      if (!m.has_data) {
        const emptyW = barW * 2 + gap;
        const rectE = svgEl("rect", {
          x: cx - emptyW / 2,
          y: pad.top + plotH - 10,
          width: emptyW,
          height: 10,
          rx: 2,
          class: "bar-empty",
        });
        const tipText = `${m.referencia} (${fmtRef(m.referencia)})\nSem fatura registrada neste mês`;
        const t = svgEl("title");
        t.textContent = tipText;
        rectE.appendChild(t);
        bindChartTooltip(rectE, tipText);
        svg.appendChild(rectE);
      } else {
        const inj = m.injetado_mes_kwh || 0;
        const comp = m.compensado_mes_kwh || 0;
        const liq = m.saldo_liquido_mes_kwh || 0;
        const injH = (inj / maxVal) * plotH;
        const compH = (comp / maxVal) * plotH;

        const tipText =
          `${m.referencia} (${fmtRef(m.referencia)})\n` +
          `Injetado (geração): ${fmtKwh(inj)}\n` +
          `Compensado (uso nas UCs): ${fmtKwh(comp)}\n` +
          `Balanço do mês: ${fmtSigned(liq, fmtKwh)}\n` +
          `Saldo acumulado: ${fmtKwh(m.saldo_total_kwh)}`;

        const gPair = svgEl("g");
        const rInj = svgEl("rect", {
          x: cx - barW - gap / 2,
          y: pad.top + plotH - injH,
          width: barW,
          height: injH,
          rx: 2.5,
          class: "bar-injected",
        });
        const rComp = svgEl("rect", {
          x: cx + gap / 2,
          y: pad.top + plotH - compH,
          width: barW,
          height: compH,
          rx: 2.5,
          class: "bar-solar",
        });
        const t = svgEl("title");
        t.textContent = tipText;
        gPair.append(t, rInj, rComp);
        const hasPdf = getInvoicesForRef(m.referencia).length > 0;
        bindChartTooltip(gPair, hasPdf ? `${tipText}\nClique para abrir o PDF` : tipText);
        if (hasPdf) bindChartPdfClick(gPair, m.referencia);
        svg.appendChild(gPair);
      }

      const xLbl = svgEl("text", { x: cx, y: height - 14, "text-anchor": "middle", class: "chart-axis-text" });
      xLbl.textContent = formatAxisTick(m.referencia, isCompact);
      svg.appendChild(xLbl);
    });

    const legend = document.createElement("div");
    legend.className = "chart-legend";
    legend.innerHTML =
      '<span class="legend-item"><span class="swatch swatch-injected"></span>Energia injetada (geração)</span>' +
      '<span class="legend-item"><span class="swatch swatch-solar"></span>Créditos compensados nas UCs</span>';
    dEls.chartCreditsHost.append(svg, legend);
    dEls.chartCreditsCaption.textContent =
      `Fluxo mensal entre geração injetada e créditos efetivamente compensados nas faturas (${timeline[0].referencia} a ${timeline[timeline.length - 1].referencia}).`;
    scrollChartToEnd(dEls.chartCreditsHost, isCompact);
  }
}

function renderCreditsAnalysis(credits) {
  if (!credits || !credits.per_uc || credits.per_uc.length === 0) {
    dEls.creditsAnalysisSection.hidden = true;
    return;
  }
  dEls.creditsAnalysisSection.hidden = false;

  const s = credits.summary || {};
  const perUc = credits.per_uc || [];
  const timeline = credits.balance_timeline || [];
  const insights = credits.insights || [];

  dEls.creditsAnalysisSubtitle.textContent =
    `Monitoramento dedicado de ${s.ucs_totais || perUc.length} unidade(s) · referência mais recente: ${s.ultima_referencia_saldo ? `${fmtRef(s.ultima_referencia_saldo)} (${s.ultima_referencia_saldo})` : "—"}.`;

  // 1. KPIs exclusivos de créditos e saldos
  dEls.credKpiTotal.textContent = fmtKwh(s.saldo_total_disponivel_kwh);
  dEls.credKpiTotalSub.textContent =
    `${s.ucs_com_saldo_positivo || 0} de ${s.ucs_totais || 0} UC(s) com reserva · ${s.ucs_zeradas || 0} zerada(s)`;

  dEls.credKpiValor.textContent = fmtMoney(s.valor_estimado_saldo_rs);
  dEls.credKpiValorSub.textContent =
    s.tarifa_credito_media_rs_kwh !== null
      ? `Tarifa média do crédito GD: ${fmtTariff(s.tarifa_credito_media_rs_kwh)}`
      : "Sem compensação recente para precificar o kWh";

  dEls.credKpiAutonomia.textContent = fmtAutonomia(s.autonomia_media_meses);
  const ritmoTxt =
    s.taxa_acumulo_mensal_kwh !== null && s.taxa_acumulo_mensal_kwh !== undefined
      ? ` · Ritmo recente: ${fmtSigned(s.taxa_acumulo_mensal_kwh, (v) => `${fmtNum.format(v)} kWh/mês`)}`
      : "";
  dEls.credKpiAutonomiaSub.textContent =
    s.consumo_medio_mensal_parque_kwh !== null
      ? `Consumo médio: ${fmtKwh(s.consumo_medio_mensal_parque_kwh)}/mês${ritmoTxt}`
      : "Consumo médio não disponível";

  dEls.credKpiExpirar.textContent = fmtKwh(s.creditos_a_expirar_total_kwh);
  dEls.credKpiExpCard.classList.toggle("kpi-alert", Boolean(s.tem_alerta_expiracao));
  dEls.credKpiExpirarSub.textContent = s.tem_alerta_expiracao
    ? "Atenção: há créditos prestes a expirar nas faturas!"
    : "Nenhum crédito previsto para expirar nos próximos 30 dias";

  // 2. Insights automáticos
  dEls.creditsInsightsList.replaceChildren();
  const iconMap = { ok: "✓", info: "ℹ", aviso: "⚠", alerta: "⛔" };
  for (const ins of insights) {
    const card = document.createElement("article");
    card.className = `insight-card insight-${ins.nivel || "info"}`;
    const title = document.createElement("strong");
    title.textContent = `${iconMap[ins.nivel] || "ℹ"} ${ins.titulo}`;
    const body = document.createElement("p");
    body.textContent = ins.texto;
    card.append(title, body);
    dEls.creditsInsightsList.appendChild(card);
  }

  // 3. Cartões de saldo disponível por UC
  dEls.creditsUcCards.replaceChildren();
  for (const u of perUc) {
    const card = document.createElement("article");
    card.className = `credit-uc-card${u.is_geradora ? " is-generator" : ""}`;

    const head = document.createElement("div");
    head.className = "credit-uc-head";
    head.appendChild(createUcBadge(u.uc, u.is_geradora, u.apelido));
    head.appendChild(createReserveStatusBadge(u.status_reserva));
    card.appendChild(head);

    if (u.endereco) {
      const addr = document.createElement("p");
      addr.className = "credit-uc-addr";
      addr.textContent = u.endereco;
      card.appendChild(addr);
    }

    const bal = document.createElement("div");
    bal.className = "credit-uc-balance";
    const strongBal = document.createElement("strong");
    strongBal.className = u.saldo_disponivel_kwh > 0 ? "text-solar" : "";
    strongBal.textContent = fmtKwh(u.saldo_disponivel_kwh);
    const valEst = document.createElement("span");
    valEst.className = "hint";
    valEst.textContent =
      u.valor_estimado_saldo_rs !== null
        ? `≈ ${fmtMoney(u.valor_estimado_saldo_rs)}`
        : "—";
    bal.append(strongBal, valEst);
    card.appendChild(bal);

    const track = document.createElement("div");
    track.className = "cat-track";
    const fill = document.createElement("div");
    fill.className = `cat-fill ${u.is_geradora ? "cat-fill-generator" : "cat-fill-solar"}`;
    fill.style.inlineSize = `${Math.min(100, u.pct_do_saldo_total > 0 ? Math.max(4, u.pct_do_saldo_total) : 0)}%`;
    track.appendChild(fill);
    card.appendChild(track);

    const metaGrid = document.createElement("div");
    metaGrid.className = "credit-uc-meta";
    const addMeta = (lbl, val) => {
      const d = document.createElement("div");
      const sLbl = document.createElement("span");
      sLbl.textContent = `${lbl}: `;
      const sVal = document.createElement("strong");
      sVal.textContent = val;
      d.append(sLbl, sVal);
      metaGrid.appendChild(d);
    };
    addMeta("Autonomia", fmtAutonomia(u.autonomia_meses));
    addMeta("% do saldo", fmtPct(u.pct_do_saldo_total));
    addMeta("Δ Últ. leitura", u.variacao_ultimo_mes_kwh !== null ? fmtSigned(u.variacao_ultimo_mes_kwh, fmtKwh) : "—");
    addMeta("Pico", u.pico_saldo_kwh > 0 ? `${fmtKwh(u.pico_saldo_kwh)} (${fmtRef(u.referencia_pico)})` : "0 kWh");
    card.appendChild(metaGrid);

    const footer = document.createElement("div");
    footer.className = "credit-uc-footer";
    const refSpan = document.createElement("span");
    refSpan.className = "hint";
    if (u.referencia_ultimo_saldo) {
      refSpan.appendChild(
        createRefPdfEl(
          u.referencia_ultimo_saldo,
          `Ref.: ${fmtRef(u.referencia_ultimo_saldo)} (${u.referencia_ultimo_saldo})`,
          { uc: u.uc }
        )
      );
    } else {
      refSpan.textContent = "Sem referência";
    }
    footer.appendChild(refSpan);

    if (perUc.length > 1) {
      const btnFilter = document.createElement("button");
      btnFilter.type = "button";
      btnFilter.className = "btn btn-secondary btn-xs no-print";
      btnFilter.textContent = "Filtrar UC";
      btnFilter.addEventListener("click", () => {
        dEls.filterUc.value = u.uc;
        dEls.filterEndereco.value = "all";
        void loadDashboard(true);
      });
      footer.appendChild(btnFilter);
    }
    card.appendChild(footer);

    dEls.creditsUcCards.appendChild(card);
  }

  // 4. Gráfico exclusivo de créditos e saldos
  renderCreditsChart(credits);

  // 5. Tabela resumo por unidade
  dEls.creditsUcTbody.replaceChildren();
  for (const u of perUc) {
    const tr = document.createElement("tr");
    if (u.is_geradora) tr.classList.add("row-generator");

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createUcBadge(u.uc, u.is_geradora, u.apelido));
    tr.appendChild(th);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    addCell(u.is_geradora ? "★ Geradora" : "Beneficiária");
    addCell(fmtKwh(u.saldo_disponivel_kwh), u.saldo_disponivel_kwh > 0 ? "text-solar" : "");
    const tdRefSaldo = document.createElement("td");
    if (u.referencia_ultimo_saldo) {
      tdRefSaldo.appendChild(
        createRefPdfEl(
          u.referencia_ultimo_saldo,
          `${fmtRef(u.referencia_ultimo_saldo)} (${u.referencia_ultimo_saldo})`,
          { uc: u.uc }
        )
      );
    } else {
      tdRefSaldo.textContent = "—";
    }
    tr.appendChild(tdRefSaldo);
    addCell(u.valor_estimado_saldo_rs !== null ? fmtMoney(u.valor_estimado_saldo_rs) : "—");
    addCell(fmtPct(u.pct_do_saldo_total));
    addCell(fmtAutonomia(u.autonomia_meses));
    addCell(u.variacao_ultimo_mes_kwh !== null ? fmtSigned(u.variacao_ultimo_mes_kwh, fmtKwh) : "—");
    addCell(
      u.taxa_acumulo_mensal_kwh !== null
        ? `${fmtSigned(u.taxa_acumulo_mensal_kwh, (v) => `${fmtNum.format(v)} kWh/mês`)}`
        : "—"
    );
    addCell(u.pico_saldo_kwh > 0 ? `${fmtKwh(u.pico_saldo_kwh)} (${fmtRef(u.referencia_pico)})` : "0 kWh");
    addCell(fmtKwh(u.creditos_a_expirar_kwh), u.creditos_a_expirar_kwh > 0 ? "text-generator" : "");

    const tdSt = document.createElement("td");
    tdSt.appendChild(createReserveStatusBadge(u.status_reserva));
    tr.appendChild(tdSt);

    dEls.creditsUcTbody.appendChild(tr);
  }

  // 6. Extrato cronológico contínuo (YYYY-MM)
  dEls.creditsLedgerTbody.replaceChildren();
  for (const m of timeline) {
    const tr = document.createElement("tr");
    if (!m.has_data) tr.classList.add("row-empty-month");

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createRefPdfEl(m.referencia, `${m.referencia} (${fmtRef(m.referencia)})`));
    tr.appendChild(th);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    addCell(fmtKwh(m.saldo_total_kwh), m.saldo_total_kwh > 0 ? "text-strong" : "");

    const tdDelta = document.createElement("td");
    if (m.delta_saldo_total_kwh !== null && Math.abs(m.delta_saldo_total_kwh) > 0.01) {
      const b = document.createElement("span");
      b.className = `badge ${m.delta_saldo_total_kwh >= 0 ? "badge-ok" : "badge-warn"}`;
      b.textContent = fmtSigned(m.delta_saldo_total_kwh, fmtKwh);
      tdDelta.appendChild(b);
    } else {
      tdDelta.textContent = "—";
    }
    tr.appendChild(tdDelta);

    addCell(m.injetado_mes_kwh !== null ? fmtKwh(m.injetado_mes_kwh) : "Sem dados", (m.injetado_mes_kwh || 0) > 0 ? "text-generator" : "");
    addCell(m.compensado_mes_kwh !== null ? fmtKwh(m.compensado_mes_kwh) : "Sem dados");
    addCell(m.saldo_liquido_mes_kwh !== null ? fmtSigned(m.saldo_liquido_mes_kwh, fmtKwh) : "—");
    addCell(m.a_expirar_mes_kwh > 0 ? fmtKwh(m.a_expirar_mes_kwh) : "0 kWh");

    const saldos = m.saldos_por_uc || {};
    const parts = perUc
      .filter((u) => saldos[u.uc] !== null && saldos[u.uc] !== undefined && saldos[u.uc] > 0)
      .map((u) => `${u.is_geradora ? "★ " : ""}UC ${u.uc}: ${fmtKwh(saldos[u.uc])}`);
    addCell(parts.length > 0 ? parts.join(" · ") : "Todas zeradas (0 kWh)");

    dEls.creditsLedgerTbody.appendChild(tr);
  }
}

function populateComparator(chartSeries) {
  const valid = (chartSeries || []).filter((m) => m.has_data !== false);
  if (valid.length < 2) {
    dEls.comparatorSection.hidden = true;
    return;
  }
  dEls.comparatorSection.hidden = false;

  const prevA = dEls.compareA.value;
  const prevB = dEls.compareB.value;
  dEls.compareA.replaceChildren();
  dEls.compareB.replaceChildren();

  for (const m of valid) {
    const ucsSuffix = m.qtd_ucs > 1 ? ` · ${m.qtd_ucs} UCs` : "";
    for (const sel of [dEls.compareA, dEls.compareB]) {
      const opt = document.createElement("option");
      opt.value = m.referencia;
      opt.textContent = `${fmtRef(m.referencia)} (${m.referencia}${ucsSuffix})`;
      sel.appendChild(opt);
    }
  }

  const refs = new Set(valid.map((m) => m.referencia));
  dEls.compareA.value = refs.has(prevA) ? prevA : valid[valid.length - 2].referencia;
  dEls.compareB.value = refs.has(prevB) ? prevB : valid[valid.length - 1].referencia;

  renderComparator();
}

function renderComparator() {
  const series = (dashState.payload?.chart_monthly_series || []).filter((m) => m.has_data !== false);
  const a = series.find((m) => m.referencia === dEls.compareA.value);
  const b = series.find((m) => m.referencia === dEls.compareB.value);
  dEls.compareCards.replaceChildren();
  if (!a || !b) return;

  const rows = [
    {
      label: "Valor pago",
      valA: a.valor_total,
      valB: b.valor_total,
      fmt: fmtMoney,
      goodWhenDown: true,
    },
    {
      label: "Economia solar",
      valA: a.desconto_solar_rs,
      valB: b.desconto_solar_rs,
      fmt: fmtMoney,
      goodWhenDown: false,
    },
    {
      label: "Estimado sem solar",
      valA: a.valor_sem_solar_estimado_rs,
      valB: b.valor_sem_solar_estimado_rs,
      fmt: fmtMoney,
      goodWhenDown: true,
    },
    {
      label: "Consumo medido",
      valA: a.consumo_kwh,
      valB: b.consumo_kwh,
      fmt: fmtKwh,
      goodWhenDown: true,
    },
    {
      label: "Compensado GD",
      valA: a.energia_compensada_kwh,
      valB: b.energia_compensada_kwh,
      fmt: fmtKwh,
      goodWhenDown: false,
    },
    {
      label: "Custo efetivo / kWh",
      valA: a.custo_kwh_real,
      valB: b.custo_kwh_real,
      fmt: fmtTariff,
      goodWhenDown: true,
    },
  ];

  for (const item of rows) {
    const card = document.createElement("article");
    card.className = "compare-card";

    const title = document.createElement("span");
    title.className = "metric-label";
    title.textContent = item.label;

    const vals = document.createElement("div");
    vals.className = "compare-values";
    const spanA = document.createElement("span");
    spanA.textContent = `${fmtRef(a.referencia)}: ${item.fmt(item.valA)}`;
    const spanB = document.createElement("strong");
    spanB.textContent = `${fmtRef(b.referencia)}: ${item.fmt(item.valB)}`;
    vals.append(spanA, spanB);

    const deltaBadge = document.createElement("span");
    if (item.valA !== null && item.valB !== null) {
      const diff = item.valB - item.valA;
      const pct = Math.abs(item.valA) > 1e-9 ? (diff / Math.abs(item.valA)) * 100 : null;
      const isGood = item.goodWhenDown ? diff <= 0 : diff >= 0;
      const cls = Math.abs(diff) < 1e-6 ? "badge-neutral" : isGood ? "badge-ok" : "badge-warn";
      deltaBadge.className = `badge ${cls}`;
      const pctTxt = pct !== null ? ` (${fmtSigned(pct, (v) => `${fmtNum.format(v)}%`)})` : "";
      deltaBadge.textContent = `Δ ${fmtSigned(diff, item.fmt)}${pctTxt}`;
    } else {
      deltaBadge.className = "badge badge-neutral";
      deltaBadge.textContent = "—";
    }

    card.append(title, vals, deltaBadge);
    dEls.compareCards.appendChild(card);
  }
}

function renderYoY(yoyList) {
  dEls.yoyTbody.replaceChildren();
  if (!yoyList || yoyList.length === 0) {
    dEls.yoySection.hidden = true;
    return;
  }
  dEls.yoySection.hidden = false;

  for (const row of yoyList) {
    const tr = document.createElement("tr");

    const tdComp = document.createElement("td");
    tdComp.append(
      createRefPdfEl(row.mes_atual, fmtRef(row.mes_atual)),
      document.createTextNode(" × "),
      createRefPdfEl(row.mes_anterior, fmtRef(row.mes_anterior))
    );

    const tdPrev = document.createElement("td");
    tdPrev.textContent = fmtKwh(row.consumo_anterior_kwh);

    const tdCurr = document.createElement("td");
    tdCurr.textContent = fmtKwh(row.consumo_atual_kwh);

    const tdDelta = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge ${row.delta_kwh <= 0 ? "badge-ok" : "badge-warn"}`;
    const pctStr = row.delta_pct !== null ? ` (${fmtSigned(row.delta_pct, (v) => `${fmtNum.format(v)}%`)})` : "";
    badge.textContent = `${fmtSigned(row.delta_kwh, fmtKwh)}${pctStr}`;
    tdDelta.appendChild(badge);

    tr.append(tdComp, tdPrev, tdCurr, tdDelta);
    dEls.yoyTbody.appendChild(tr);
  }
}

function renderCategories(categories) {
  dEls.categoriesBars.replaceChildren();
  if (!categories || categories.length === 0) {
    dEls.categoriesSection.hidden = true;
    return;
  }
  dEls.categoriesSection.hidden = false;
  const maxAbs = Math.max(...categories.map((c) => Math.abs(c.valor_rs)), 1);

  for (const cat of categories) {
    const row = document.createElement("div");
    row.className = "cat-row";

    const head = document.createElement("div");
    head.className = "cat-row-head";
    const lbl = document.createElement("span");
    lbl.textContent = cat.label;
    const val = document.createElement("strong");
    val.textContent = fmtMoney(cat.valor_rs);
    val.className = cat.valor_rs < 0 ? "text-solar" : "";
    head.append(lbl, val);

    const track = document.createElement("div");
    track.className = "cat-track";
    const fill = document.createElement("div");
    fill.className = `cat-fill ${cat.valor_rs < 0 ? "cat-fill-solar" : "cat-fill-cost"}`;
    fill.style.inlineSize = `${Math.max(4, (Math.abs(cat.valor_rs) / maxAbs) * 100)}%`;
    track.appendChild(fill);

    row.append(head, track);
    dEls.categoriesBars.appendChild(row);
  }
}

const CATEGORY_LABELS = {
  consumo: "Consumo (TE + TUSD)",
  energia_injetada_gd: "Desconto Solar (GD)",
  iluminacao_publica: "Iluminação Pública (CIP)",
  fio_b: "Fio B GD",
  bandeira: "Bandeira",
  tributos_encargos: "Tributos / Encargos",
  multas_juros: "Multas / Juros",
  descontos_outros: "Outros Descontos",
  outros: "Outros",
};

function fmtTariff5(v) {
  if (v === null || v === undefined) return "—";
  return `R$ ${Number(v).toFixed(5).replace(".", ",")}`;
}

function createUcBadge(uc, isGeradora, apelido = "") {
  const wrap = document.createElement("span");
  wrap.className = "uc-cell-wrap";
  const label = apelido ? `${uc} (${apelido})` : uc || "—";
  const text = document.createElement("span");
  text.textContent = label;
  wrap.appendChild(text);
  if (isGeradora) {
    const badge = document.createElement("span");
    badge.className = "badge badge-generator";
    badge.textContent = "★ Geradora";
    wrap.appendChild(badge);
  }
  return wrap;
}

async function toggleUcGeneratorRole(uc, currentlyGenerator) {
  const nextPapel = currentlyGenerator ? "beneficiaria" : "geradora";
  const res = await fetch(`/api/ucs/${encodeURIComponent(uc)}/role`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ papel: nextPapel }),
  });
  if (!res.ok) {
    setStatus(`Não foi possível atualizar o papel da UC ${uc}.`, "error");
    return;
  }
  setStatus(
    nextPapel === "geradora"
      ? `UC ${uc} destacada como UC Geradora.`
      : `UC ${uc} marcada como Beneficiária.`,
    "ok"
  );
  await loadDashboard(false);
}

function renderGdAllocation(gd) {
  if (!gd || !gd.ucs || gd.ucs.length === 0) {
    dEls.gdAllocationSection.hidden = true;
    return;
  }
  dEls.gdAllocationSection.hidden = false;

  const hasGenCredits = (gd.disponibilizado_geradora_kwh || 0) > 0;
  dEls.gdAllocationSubtitle.textContent = hasGenCredits
    ? "Comparação entre os kWh disponibilizados pela UC Geradora e o percentual (%) gasto por cada UC no período."
    : "Ainda não há kWh injetados registrados em uma UC Geradora neste período. Carregue as faturas da UC Geradora (ou destaque-a abaixo) para comparar o % sobre os créditos disponibilizados.";

  dEls.gdMetricDisp.textContent = fmtKwh(gd.disponibilizado_geradora_kwh);
  dEls.gdMetricSpent.textContent = fmtKwh(gd.total_gasto_ucs_kwh);
  dEls.gdMetricUtil.textContent =
    gd.taxa_aproveitamento_pct !== null ? fmtPct(gd.taxa_aproveitamento_pct) : "Aguardando geradora";
  dEls.gdMetricNet.textContent = hasGenCredits
    ? fmtSigned(gd.saldo_liquido_periodo_kwh, fmtKwh)
    : "—";

  // Barras horizontais de % gasto por UC
  dEls.gdUcBars.replaceChildren();
  for (const row of gd.ucs) {
    const pctBasis = hasGenCredits ? row.pct_sobre_geradora : row.pct_sobre_total_gasto;
    const pctLabel = hasGenCredits ? "da geradora" : "do total compensado";

    const barRow = document.createElement("div");
    barRow.className = `cat-row${row.is_geradora ? " gd-bar-generator" : ""}`;

    const head = document.createElement("div");
    head.className = "cat-row-head";
    head.appendChild(createUcBadge(row.uc, row.is_geradora, row.apelido));

    const val = document.createElement("strong");
    val.textContent = `${fmtKwh(row.creditos_gastos_kwh)} (${fmtPct(pctBasis)} ${pctLabel})`;
    head.appendChild(val);

    const track = document.createElement("div");
    track.className = "cat-track";
    const fill = document.createElement("div");
    fill.className = `cat-fill ${row.is_geradora ? "cat-fill-generator" : "cat-fill-solar"}`;
    const widthPct = Math.min(100, Math.max(pctBasis ? 3 : 0, pctBasis || 0));
    fill.style.inlineSize = `${widthPct}%`;
    track.appendChild(fill);

    barRow.append(head, track);
    dEls.gdUcBars.appendChild(barRow);
  }

  // Tabela por UC com destaque da Geradora e botão de alternância
  dEls.gdUcTbody.replaceChildren();
  for (const row of gd.ucs) {
    const tr = document.createElement("tr");
    if (row.is_geradora) tr.classList.add("row-generator");

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createUcBadge(row.uc, row.is_geradora, row.apelido));
    tr.appendChild(th);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    const tdRole = document.createElement("td");
    const roleBadge = document.createElement("span");
    roleBadge.className = `badge ${row.is_geradora ? "badge-generator" : "badge-neutral"}`;
    roleBadge.textContent = row.is_geradora ? "★ UC Geradora" : "Beneficiária";
    tdRole.appendChild(roleBadge);
    tr.appendChild(tdRole);

    addCell(String(row.qtd_faturas));
    addCell(fmtKwh(row.energia_injetada_kwh), row.is_geradora ? "text-generator" : "");
    addCell(fmtKwh(row.creditos_gastos_kwh), "text-strong");
    addCell(row.pct_sobre_geradora !== null ? fmtPct(row.pct_sobre_geradora) : "—", "text-solar");
    addCell(row.pct_sobre_total_gasto !== null ? fmtPct(row.pct_sobre_total_gasto) : "—");
    addCell(fmtKwh(row.consumo_kwh));
    addCell(fmtPct(row.cobertura_solar_pct));
    addCell(fmtMoney(row.economia_solar_rs), "text-solar");
    addCell(fmtKwh(row.saldo_creditos_atual_kwh));

    const tdAct = document.createElement("td");
    tdAct.className = "no-print";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `btn btn-sm ${row.is_geradora ? "btn-secondary" : "btn-generator"}`;
    btn.textContent = row.is_geradora ? "Marcar beneficiária" : "★ Destacar geradora";
    btn.setAttribute(
      "aria-label",
      row.is_geradora ? `Marcar UC ${row.uc} como beneficiária` : `Destacar UC ${row.uc} como geradora`
    );
    btn.addEventListener("click", () => void toggleUcGeneratorRole(row.uc, row.is_geradora));
    tdAct.appendChild(btn);
    tr.appendChild(tdAct);

    dEls.gdUcTbody.appendChild(tr);
  }

  // Balanço mensal de créditos
  const monthly = gd.monthly_balance || [];
  dEls.gdMonthlyTbody.replaceChildren();
  if (monthly.length === 0) {
    dEls.gdMonthlyBlock.hidden = true;
    return;
  }
  dEls.gdMonthlyBlock.hidden = false;

  for (const m of monthly) {
    const tr = document.createElement("tr");
    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createRefPdfEl(m.referencia, `${fmtRef(m.referencia)} (${m.referencia})`));
    tr.appendChild(th);

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    addCell(fmtKwh(m.disponibilizado_geradora_kwh), m.disponibilizado_geradora_kwh > 0 ? "text-generator" : "");
    addCell(fmtKwh(m.total_gasto_ucs_kwh));
    addCell(m.taxa_aproveitamento_pct !== null ? fmtPct(m.taxa_aproveitamento_pct) : "—");
    addCell(m.disponibilizado_geradora_kwh > 0 ? fmtSigned(m.saldo_liquido_kwh, fmtKwh) : "—");

    const tdShares = document.createElement("td");
    const shareParts = (m.ucs || []).map((u) => {
      const star = u.is_geradora ? "★ " : "";
      const pct = m.disponibilizado_geradora_kwh > 0 ? u.pct_sobre_geradora : u.pct_sobre_total_gasto;
      return `${star}UC ${u.uc}: ${fmtPct(pct)} (${fmtKwh(u.creditos_gastos_kwh)})`;
    });
    tdShares.textContent = shareParts.join(" · ") || "—";
    tr.appendChild(tdShares);

    dEls.gdMonthlyTbody.appendChild(tr);
  }
}

function populateBillingItemFilters(items) {
  const prevRef = dEls.itemsFilterRef.value || "all";
  const prevCat = dEls.itemsFilterCat.value || "all";

  const refs = Array.from(new Set(items.map((it) => it.referencia).filter(Boolean))).sort();
  const cats = Array.from(new Set(items.map((it) => it.categoria).filter(Boolean))).sort();

  dEls.itemsFilterRef.replaceChildren();
  const optAllRef = document.createElement("option");
  optAllRef.value = "all";
  optAllRef.textContent = "Todos os meses";
  dEls.itemsFilterRef.appendChild(optAllRef);
  for (const r of refs) {
    const opt = document.createElement("option");
    opt.value = r;
    opt.textContent = `${fmtRef(r)} (${r})`;
    dEls.itemsFilterRef.appendChild(opt);
  }
  dEls.itemsFilterRef.value = refs.includes(prevRef) ? prevRef : "all";

  dEls.itemsFilterCat.replaceChildren();
  const optAllCat = document.createElement("option");
  optAllCat.value = "all";
  optAllCat.textContent = "Todas as categorias";
  dEls.itemsFilterCat.appendChild(optAllCat);
  for (const c of cats) {
    const opt = document.createElement("option");
    opt.value = c;
    opt.textContent = CATEGORY_LABELS[c] || c;
    dEls.itemsFilterCat.appendChild(opt);
  }
  dEls.itemsFilterCat.value = cats.includes(prevCat) ? prevCat : "all";
}

function renderBillingItemsTable() {
  const allItems = dashState.payload?.billing_items || [];
  if (allItems.length === 0) {
    dEls.billingItemsSection.hidden = true;
    return;
  }
  dEls.billingItemsSection.hidden = false;

  const refFilter = dEls.itemsFilterRef.value || "all";
  const catFilter = dEls.itemsFilterCat.value || "all";

  const filtered = allItems.filter((it) => {
    if (refFilter !== "all" && it.referencia !== refFilter) return false;
    if (catFilter !== "all" && it.categoria !== catFilter) return false;
    return true;
  });

  const somaValor = filtered.reduce((acc, it) => acc + (it.valor_total || 0), 0);
  const somaDescontoGd = filtered
    .filter((it) => it.categoria === "energia_injetada_gd" && (it.valor_total || 0) < 0)
    .reduce((acc, it) => acc + Math.abs(it.valor_total || 0), 0);

  dEls.billingItemsSummary.textContent =
    `${filtered.length} item(ns) exibido(s) · Soma líquida: ${fmtMoney(somaValor)} · Descontos GD exibidos: ${fmtMoney(somaDescontoGd)}`;

  dEls.billingItemsTbody.replaceChildren();
  if (filtered.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 13;
    td.className = "empty-cell";
    td.textContent = "Nenhum item corresponde aos filtros selecionados.";
    tr.appendChild(td);
    dEls.billingItemsTbody.appendChild(tr);
    return;
  }

  for (const it of filtered) {
    const tr = document.createElement("tr");
    if (it.is_geradora) tr.classList.add("row-generator");

    const addCell = (txt, cls = "") => {
      const td = document.createElement("td");
      td.textContent = txt;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(createRefPdfEl(it.referencia, fmtRef(it.referencia), { faturaId: it.fatura_id }));
    tr.appendChild(th);

    const tdUc = document.createElement("td");
    tdUc.appendChild(createUcBadge(it.uc, it.is_geradora, it.uc_apelido));
    tr.appendChild(tdUc);

    addCell(it.descricao);

    const tdCat = document.createElement("td");
    const badge = document.createElement("span");
    badge.className = `badge ${it.categoria === "energia_injetada_gd" ? "badge-ok" : "badge-neutral"}`;
    badge.textContent = CATEGORY_LABELS[it.categoria] || it.categoria;
    tdCat.appendChild(badge);
    tr.appendChild(tdCat);

    addCell(it.unidade || "—");
    addCell(it.quantidade !== null ? fmtNum.format(it.quantidade) : "—");
    addCell(fmtTariff5(it.tarifa_unitaria));
    addCell(
      fmtMoney(it.valor_total),
      (it.valor_total || 0) < 0 ? "text-solar" : "text-strong"
    );
    addCell(it.pis_cofins !== null ? fmtMoney(it.pis_cofins) : "—");
    addCell(it.base_icms !== null ? fmtMoney(it.base_icms) : "—");
    addCell(it.aliquota_icms !== null ? fmtPct(it.aliquota_icms) : "—");
    addCell(it.valor_icms !== null ? fmtMoney(it.valor_icms) : "—");
    addCell(fmtTariff5(it.tarifa_sem_tributos));

    dEls.billingItemsTbody.appendChild(tr);
  }
}

function renderMonthlyTable(series) {
  dEls.monthlyTbody.replaceChildren();
  for (const m of series) {
    const tr = document.createElement("tr");
    if (m.is_geradora) tr.classList.add("row-generator");

    const addCell = (text, cls = "") => {
      const td = document.createElement("td");
      td.textContent = text;
      if (cls) td.className = cls;
      tr.appendChild(td);
    };

    const th = document.createElement("th");
    th.scope = "row";
    th.appendChild(
      createRefPdfEl(m.referencia, `${fmtRef(m.referencia)} (${m.referencia})`, { faturaId: m.fatura_id })
    );
    tr.appendChild(th);

    const tdUc = document.createElement("td");
    tdUc.appendChild(createUcBadge(m.uc, m.is_geradora, m.uc_apelido));
    tr.appendChild(tdUc);

    addCell(fmtDateBR(m.data_vencimento));
    addCell(fmtKwh(m.consumo_kwh));
    addCell(fmtKwh(m.energia_compensada_kwh));
    addCell(fmtPct(m.taxa_compensacao_pct));
    addCell(fmtMoney(m.valor_sem_solar_estimado_rs));
    addCell(`${fmtMoney(m.desconto_solar_rs)} (${fmtNum.format(m.economia_pct)}%)`, "text-solar");
    addCell(fmtMoney(m.valor_total), "text-strong");

    const tdDelta = document.createElement("td");
    if (m.delta_valor_rs !== null) {
      const b = document.createElement("span");
      b.className = `badge ${m.delta_valor_rs <= 0 ? "badge-ok" : "badge-warn"}`;
      const pTxt = m.delta_valor_pct !== null ? ` (${fmtSigned(m.delta_valor_pct, (v) => `${fmtNum.format(v)}%`)})` : "";
      b.textContent = `${fmtSigned(m.delta_valor_rs, fmtMoney)}${pTxt}`;
      tdDelta.appendChild(b);
    } else {
      tdDelta.textContent = "—";
    }
    tr.appendChild(tdDelta);

    addCell(fmtTariff(m.custo_kwh_real));
    addCell(fmtMoney(m.iluminacao_publica_rs));
    addCell(fmtMoney((m.tributos_icms_rs || 0) + (m.tributos_pis_cofins_rs || 0)));
    addCell(m.bandeira_tarifaria || "—");
    addCell(fmtKwh(m.saldo_creditos_kwh));

    dEls.monthlyTbody.appendChild(tr);
  }
}

function updatePrintHeader(payload) {
  if (!dEls.printFiltersLine) return;
  const sel = payload.filters?.selected || {};
  const parts = [];
  parts.push(`UC: ${sel.uc && sel.uc !== "all" ? sel.uc : "Todas"}`);
  parts.push(`Endereço: ${sel.endereco && sel.endereco !== "all" ? sel.endereco : "Todos"}`);
  const inicio = sel.start_ref ? fmtRef(sel.start_ref) : payload.summary?.periodo_inicio ? fmtRef(payload.summary.periodo_inicio) : "—";
  const fim = sel.end_ref ? fmtRef(sel.end_ref) : payload.summary?.periodo_fim ? fmtRef(payload.summary.periodo_fim) : "—";
  parts.push(`Período: ${inicio} a ${fim}`);
  parts.push(`Gerado em: ${new Date().toLocaleString("pt-BR")}`);
  dEls.printFiltersLine.textContent = parts.join(" | ");
}

function renderDashboard(payload) {
  dashState.payload = payload;
  populateFilters(payload.filters || {});
  updatePrintHeader(payload);

  const hasData = Boolean(payload.has_data);
  dEls.emptyState.hidden = hasData;
  dEls.kpiSection.hidden = !hasData;
  dEls.chartMoneySection.hidden = !hasData;
  dEls.chartEnergySection.hidden = !hasData;
  dEls.monthlyTableSection.hidden = !hasData;

  if (!hasData) {
    dEls.chartUcLinesSection.hidden = true;
    dEls.creditsAnalysisSection.hidden = true;
    dEls.consumptionAnalysisSection.hidden = true;
    dEls.comparatorSection.hidden = true;
    dEls.yoySection.hidden = true;
    dEls.categoriesSection.hidden = true;
    dEls.gdAllocationSection.hidden = true;
    dEls.billingItemsSection.hidden = true;
    dEls.missingInvoicesSection.hidden = true;
    return;
  }

  const chartSeries = payload.chart_monthly_series?.length
    ? payload.chart_monthly_series
    : payload.monthly_series;

  renderKpis(payload.summary);
  renderMoneyChart(chartSeries);
  renderEnergyChart(chartSeries, payload.consumption_analysis);
  renderUcLineChart(payload);
  renderCreditsAnalysis(payload.credits_analysis);
  renderConsumptionAnalysis(payload.consumption_analysis);
  populateComparator(chartSeries);
  renderYoY(payload.yoy_comparisons);
  renderCategories(payload.category_totals);
  renderGdAllocation(payload.gd_allocation);
  renderMonthlyTable(payload.monthly_series);
  populateBillingItemFilters(payload.billing_items || []);
  renderBillingItemsTable();
  populateMissingUcFilter(payload.missing_invoices || []);
  renderMissingInvoicesTable();
}

async function loadDashboard(announce = false) {
  const params = new URLSearchParams();
  if (dEls.filterUc.value && dEls.filterUc.value !== "all") {
    params.set("uc", dEls.filterUc.value);
  }
  if (dEls.filterEndereco.value && dEls.filterEndereco.value !== "all") {
    params.set("endereco", dEls.filterEndereco.value);
  }
  if (dEls.filterStart.value) {
    params.set("start_ref", dEls.filterStart.value);
  }
  if (dEls.filterEnd.value) {
    params.set("end_ref", dEls.filterEnd.value);
  }

  const query = params.toString();
  const res = await fetch(`/api/dashboard${query ? `?${query}` : ""}`);
  if (!res.ok) {
    setStatus("Erro ao carregar dados do dashboard.", "error");
    return;
  }
  const payload = await res.json();
  renderDashboard(payload);
  if (announce) {
    setStatus(`Dashboard atualizado (${payload.summary?.qtd_faturas ?? 0} fatura(s) no período).`, "ok");
  }
}

dEls.filterForm.addEventListener("submit", (e) => {
  e.preventDefault();
  void loadDashboard(true);
});

dEls.btnClearFilters.addEventListener("click", () => {
  dEls.filterUc.value = "all";
  dEls.filterEndereco.value = "all";
  dEls.filterStart.value = "";
  dEls.filterEnd.value = "";
  void loadDashboard(true);
});

dEls.btnPrintPdf.addEventListener("click", () => {
  if (dashState.payload) {
    updatePrintHeader(dashState.payload);
  }
  window.print();
});

dEls.btnRefresh.addEventListener("click", () => {
  void loadDashboard(true);
});

function setMoneyMode(mode) {
  dashState.moneyMode = mode;
  for (const [btn, target] of [
    [dEls.btnModeMonthly, "monthly"],
    [dEls.btnModeSavings, "savings"],
    [dEls.btnModeCumulative, "cumulative"],
  ]) {
    if (!btn) continue;
    const active = target === mode;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  }
  if (dashState.payload) {
    renderMoneyChart(dashState.payload.chart_monthly_series || dashState.payload.monthly_series);
  }
}

dEls.btnModeMonthly.addEventListener("click", () => setMoneyMode("monthly"));
if (dEls.btnModeSavings) {
  dEls.btnModeSavings.addEventListener("click", () => setMoneyMode("savings"));
}
dEls.btnModeCumulative.addEventListener("click", () => setMoneyMode("cumulative"));

for (const lineBtn of document.querySelectorAll("[data-line-metric]")) {
  lineBtn.addEventListener("click", () => {
    const metric = lineBtn.getAttribute("data-line-metric") || "consumo_kwh";
    dashState.lineMetric = metric;
    for (const other of document.querySelectorAll("[data-line-metric]")) {
      const active = other === lineBtn;
      other.classList.toggle("is-active", active);
      other.setAttribute("aria-pressed", String(active));
    }
    if (dashState.payload) renderUcLineChart(dashState.payload);
  });
}

dEls.missingFilterUc.addEventListener("change", renderMissingInvoicesTable);

dEls.btnCopyMissing.addEventListener("click", async () => {
  const allMissing = dashState.payload?.missing_invoices || [];
  const ucFilter = dEls.missingFilterUc.value || "all";
  const rows = ucFilter === "all" ? allMissing : allMissing.filter((m) => m.uc === ucFilter);
  if (rows.length === 0) {
    setStatus("Não há faturas ausentes para copiar.", "warn");
    return;
  }
  const text = rows
    .map((m) => `${m.uc}\t${m.endereco || ""}\t${m.referencia} (${m.referencia_br})`)
    .join("\n");
  try {
    await navigator.clipboard.writeText(`UC\tEndereço\tAno/Mês\n${text}`);
    setStatus(`${rows.length} registro(s) de faturas ausentes copiado(s) para a área de transferência.`, "ok");
  } catch {
    setStatus("Não foi possível acessar a área de transferência do navegador.", "warn");
  }
});

dEls.btnEnergyGd.addEventListener("click", () => {
  dashState.energyMode = "gd";
  dEls.btnEnergyGd.classList.add("is-active");
  dEls.btnEnergyGd.setAttribute("aria-pressed", "true");
  dEls.btnEnergyHistory.classList.remove("is-active");
  dEls.btnEnergyHistory.setAttribute("aria-pressed", "false");
  if (dashState.payload) {
    renderEnergyChart(
      dashState.payload.chart_monthly_series || dashState.payload.monthly_series,
      dashState.payload.consumption_analysis
    );
  }
});

dEls.btnEnergyHistory.addEventListener("click", () => {
  dashState.energyMode = "history";
  dEls.btnEnergyHistory.classList.add("is-active");
  dEls.btnEnergyHistory.setAttribute("aria-pressed", "true");
  dEls.btnEnergyGd.classList.remove("is-active");
  dEls.btnEnergyGd.setAttribute("aria-pressed", "false");
  if (dashState.payload) {
    renderEnergyChart(
      dashState.payload.chart_monthly_series || dashState.payload.monthly_series,
      dashState.payload.consumption_analysis
    );
  }
});

dEls.btnConsMatrix.addEventListener("click", () => {
  dashState.consumptionView = "matrix";
  dEls.btnConsMatrix.classList.add("is-active");
  dEls.btnConsMatrix.setAttribute("aria-pressed", "true");
  dEls.btnConsTimeline.classList.remove("is-active");
  dEls.btnConsTimeline.setAttribute("aria-pressed", "false");
  dEls.consMatrixWrap.hidden = false;
  dEls.consTimelineWrap.hidden = true;
});

dEls.btnConsTimeline.addEventListener("click", () => {
  dashState.consumptionView = "timeline";
  dEls.btnConsTimeline.classList.add("is-active");
  dEls.btnConsTimeline.setAttribute("aria-pressed", "true");
  dEls.btnConsMatrix.classList.remove("is-active");
  dEls.btnConsMatrix.setAttribute("aria-pressed", "false");
  dEls.consMatrixWrap.hidden = true;
  dEls.consTimelineWrap.hidden = false;
});

dEls.btnCreditsChartBalance.addEventListener("click", () => {
  dashState.creditsChartMode = "balance";
  dEls.btnCreditsChartBalance.classList.add("is-active");
  dEls.btnCreditsChartBalance.setAttribute("aria-pressed", "true");
  dEls.btnCreditsChartFlow.classList.remove("is-active");
  dEls.btnCreditsChartFlow.setAttribute("aria-pressed", "false");
  if (dashState.payload?.credits_analysis) {
    renderCreditsChart(dashState.payload.credits_analysis);
  }
});

dEls.btnCreditsChartFlow.addEventListener("click", () => {
  dashState.creditsChartMode = "flow";
  dEls.btnCreditsChartFlow.classList.add("is-active");
  dEls.btnCreditsChartFlow.setAttribute("aria-pressed", "true");
  dEls.btnCreditsChartBalance.classList.remove("is-active");
  dEls.btnCreditsChartBalance.setAttribute("aria-pressed", "false");
  if (dashState.payload?.credits_analysis) {
    renderCreditsChart(dashState.payload.credits_analysis);
  }
});

dEls.btnCreditsTblUc.addEventListener("click", () => {
  dashState.creditsTableMode = "uc";
  dEls.btnCreditsTblUc.classList.add("is-active");
  dEls.btnCreditsTblUc.setAttribute("aria-pressed", "true");
  dEls.btnCreditsTblLedger.classList.remove("is-active");
  dEls.btnCreditsTblLedger.setAttribute("aria-pressed", "false");
  dEls.creditsUcTableWrap.hidden = false;
  dEls.creditsLedgerWrap.hidden = true;
});

dEls.btnCreditsTblLedger.addEventListener("click", () => {
  dashState.creditsTableMode = "ledger";
  dEls.btnCreditsTblLedger.classList.add("is-active");
  dEls.btnCreditsTblLedger.setAttribute("aria-pressed", "true");
  dEls.btnCreditsTblUc.classList.remove("is-active");
  dEls.btnCreditsTblUc.setAttribute("aria-pressed", "false");
  dEls.creditsUcTableWrap.hidden = true;
  dEls.creditsLedgerWrap.hidden = false;
});

for (const presetBtn of document.querySelectorAll(".period-presets [data-preset]")) {
  presetBtn.addEventListener("click", () => {
    const refs = dashState.payload?.filters?.referencias || [];
    if (refs.length === 0) return;
    const preset = presetBtn.getAttribute("data-preset");
    const lastRef = refs[refs.length - 1];
    if (preset === "all") {
      dEls.filterStart.value = "";
      dEls.filterEnd.value = "";
    } else if (preset === "year") {
      const latestYear = lastRef.split("-")[0];
      const firstOfYear = refs.find((r) => r.startsWith(`${latestYear}-`)) || refs[0];
      dEls.filterStart.value = firstOfYear;
      dEls.filterEnd.value = lastRef;
    } else {
      const n = preset === "6m" ? 6 : preset === "12m" ? 12 : 24;
      const startIdx = Math.max(0, refs.length - n);
      dEls.filterStart.value = refs[startIdx];
      dEls.filterEnd.value = lastRef;
    }
    void loadDashboard(true);
  });
}

dEls.compareA.addEventListener("change", renderComparator);
dEls.compareB.addEventListener("change", renderComparator);
dEls.itemsFilterRef.addEventListener("change", renderBillingItemsTable);
dEls.itemsFilterCat.addEventListener("change", renderBillingItemsTable);

if (dEls.pdfDialog) {
  dEls.pdfDialog.addEventListener("click", (ev) => {
    if (ev.target === dEls.pdfDialog) {
      dEls.pdfDialog.close();
    }
  });
}

void loadDashboard(false);
