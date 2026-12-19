"use strict";

const state = {
  activeRunId: null,
  activeLogs: [],
  eventSource: null,
  runs: [],
};

const els = {
  statusBanner: document.getElementById("status-banner"),
  uploadForm: document.getElementById("upload-form"),
  dropzone: document.getElementById("dropzone"),
  pdfInput: document.getElementById("pdf-input"),
  selectedSummary: document.getElementById("selected-files-summary"),
  optAutoRun: document.getElementById("opt-auto-run"),
  optOcr: document.getElementById("opt-ocr"),
  optForce: document.getElementById("opt-force"),
  pdfPassword: document.getElementById("pdf-password"),
  btnTogglePassword: document.getElementById("btn-toggle-password"),
  sourceDirInput: document.getElementById("source-dir-input"),
  optMoveSource: document.getElementById("opt-move-source"),
  btnScanFolder: document.getElementById("btn-scan-folder"),
  btnUpload: document.getElementById("btn-upload"),
  btnRunNow: document.getElementById("btn-run-now"),
  btnRefreshAll: document.getElementById("btn-refresh-all"),
  btnCopyLogs: document.getElementById("btn-copy-logs"),
  activeRunBadge: document.getElementById("active-run-badge"),
  metricRunId: document.getElementById("metric-run-id"),
  metricProgress: document.getElementById("metric-progress"),
  metricOk: document.getElementById("metric-ok"),
  metricPartial: document.getElementById("metric-partial"),
  metricDuplicate: document.getElementById("metric-duplicate"),
  metricIgnored: document.getElementById("metric-ignored"),
  metricError: document.getElementById("metric-error"),
  progressEl: document.getElementById("run-progress"),
  progressLabel: document.getElementById("run-progress-label"),
  optAutoscroll: document.getElementById("opt-autoscroll"),
  logConsole: document.getElementById("log-console"),
  filesCountBadge: document.getElementById("files-count-badge"),
  filesTbody: document.getElementById("files-tbody"),
  runsCountBadge: document.getElementById("runs-count-badge"),
  runsTbody: document.getElementById("runs-tbody"),
  tablesUpdatedAt: document.getElementById("tables-updated-at"),
  tablesTbody: document.getElementById("tables-tbody"),
  previewSection: document.getElementById("preview-section"),
  previewTitle: document.getElementById("preview-title"),
  previewThead: document.getElementById("preview-thead"),
  previewTbody: document.getElementById("preview-tbody"),
  btnClosePreview: document.getElementById("btn-close-preview"),
};

function setStatus(message, tone = "ok") {
  els.statusBanner.textContent = message;
  els.statusBanner.className = `status-banner visible is-${tone}`;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes)) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatIsoTime(iso) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString("pt-BR");
  } catch {
    return iso;
  }
}

function formatShortTime(iso) {
  if (!iso) return "--:--:--";
  try {
    return new Date(iso).toLocaleTimeString("pt-BR");
  } catch {
    return iso;
  }
}

function statusMeta(status) {
  switch (status) {
    case "queued":
      return { label: "Na fila", cls: "badge-running" };
    case "running":
      return { label: "Em execução", cls: "badge-running" };
    case "completed":
      return { label: "Concluída", cls: "badge-ok" };
    case "completed_with_errors":
      return { label: "Concluída com erros", cls: "badge-warn" };
    case "failed":
      return { label: "Falhou", cls: "badge-error" };
    default:
      return { label: status || "Desconhecido", cls: "badge-neutral" };
  }
}

function createBadge(status) {
  const { label, cls } = statusMeta(status);
  const span = document.createElement("span");
  span.className = `badge ${cls}`;
  span.textContent = label;
  return span;
}

function updateSelectedFilesSummary() {
  const list = els.pdfInput.files;
  if (!list || list.length === 0) {
    els.selectedSummary.textContent = "Nenhum arquivo selecionado.";
    return;
  }
  const names = Array.from(list).map((f) => f.name);
  const totalBytes = Array.from(list).reduce((acc, f) => acc + f.size, 0);
  els.selectedSummary.textContent = `${list.length} arquivo(s) selecionado(s) (${formatBytes(totalBytes)}): ${names.slice(0, 4).join(", ")}${names.length > 4 ? "..." : ""}`;
}

function renderRunHeader(run) {
  if (!run) return;
  const meta = statusMeta(run.status);
  els.activeRunBadge.textContent = meta.label;
  els.activeRunBadge.className = `badge ${meta.cls}`;
  els.metricRunId.textContent = run.run_id;
  els.metricProgress.textContent = `${run.processed_files ?? 0} / ${run.total_files ?? 0}`;
  els.metricOk.textContent = String(run.ok_count ?? 0);
  els.metricPartial.textContent = String(run.partial_count ?? 0);
  if (els.metricDuplicate) {
    els.metricDuplicate.textContent = String(run.duplicate_count ?? 0);
  }
  if (els.metricIgnored) {
    els.metricIgnored.textContent = String(run.ignored_count ?? 0);
  }
  els.metricError.textContent = String(run.error_count ?? 0);

  const total = Number(run.total_files || 0);
  const processed = Number(run.processed_files || 0);

  if (run.status === "queued" || (run.status === "running" && total === 0)) {
    els.progressEl.removeAttribute("value");
    els.progressLabel.textContent = run.status === "queued" ? "Execução aguardando na fila..." : "Descobrindo PDFs...";
  } else if (run.status === "running") {
    els.progressEl.max = Math.max(total, 1);
    els.progressEl.value = processed;
    const current = run.current_file ? `Processando ${run.current_file}...` : "Finalizando exportação...";
    els.progressLabel.textContent = `${current} (${processed} de ${total})`;
  } else {
    els.progressEl.max = Math.max(total, 1);
    els.progressEl.value = Math.max(total, 1);
    els.progressLabel.textContent = `Finalizada em ${formatIsoTime(run.finished_at)} — ${meta.label}.`;
  }
}

function appendLogEntry(entry, recordInState = true) {
  if (!entry) return;
  if (recordInState) {
    state.activeLogs.push(entry);
  }
  const empty = els.logConsole.querySelector(".log-empty");
  if (empty) empty.remove();

  const row = document.createElement("div");
  row.className = "log-line";

  const ts = document.createElement("span");
  ts.className = "log-ts";
  ts.textContent = `[${formatShortTime(entry.ts)}]`;

  const lvl = document.createElement("span");
  const levelName = (entry.level || "info").toLowerCase();
  lvl.className = `log-lvl log-lvl-${levelName}`;
  lvl.textContent = levelName.toUpperCase();

  const msg = document.createElement("span");
  msg.className = "log-msg";
  msg.textContent = entry.message || "";

  row.append(ts, lvl, msg);
  els.logConsole.appendChild(row);

  if (els.optAutoscroll.checked) {
    els.logConsole.scrollTop = els.logConsole.scrollHeight;
  }
}

function renderAllLogs(logs) {
  state.activeLogs = Array.isArray(logs) ? [...logs] : [];
  els.logConsole.replaceChildren();
  if (state.activeLogs.length === 0) {
    const p = document.createElement("p");
    p.className = "log-empty";
    p.textContent = "Nenhum log registrado nesta execução.";
    els.logConsole.appendChild(p);
    return;
  }
  for (const entry of state.activeLogs) {
    appendLogEntry(entry, false);
  }
}

function formatLogsAsText() {
  return state.activeLogs
    .map((entry) => {
      const ts = formatShortTime(entry.ts);
      const lvl = String(entry.level || "info").toUpperCase().padEnd(7, " ");
      return `[${ts}] ${lvl} ${entry.message || ""}`;
    })
    .join("\n");
}

async function copyActiveLogs() {
  const text = formatLogsAsText();
  if (!text) {
    setStatus("Não há logs para copiar na execução selecionada.", "warn");
    return;
  }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
    } else {
      const area = document.createElement("textarea");
      area.value = text;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    const prevText = els.btnCopyLogs.textContent;
    els.btnCopyLogs.textContent = "Logs copiados!";
    setStatus(`${state.activeLogs.length} linha(s) de log copiadas para a área de transferência.`, "ok");
    setTimeout(() => {
      els.btnCopyLogs.textContent = prevText;
    }, 2000);
  } catch {
    setStatus("Não foi possível copiar automaticamente. Selecione o console e copie com Ctrl+C.", "warn");
  }
}

function closeEventStream() {
  if (state.eventSource) {
    state.eventSource.close();
    state.eventSource = null;
  }
}

function watchRun(runId) {
  if (!runId) return;
  closeEventStream();
  state.activeRunId = runId;
  highlightSelectedRunRow();

  const es = new EventSource(`/api/runs/${encodeURIComponent(runId)}/events`);
  state.eventSource = es;

  es.onmessage = (event) => {
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }

    if (payload.type === "snapshot" && payload.run) {
      renderRunHeader(payload.run);
      renderAllLogs(payload.run.logs || []);
      return;
    }

    if (payload.run) {
      renderRunHeader(payload.run);
    }
    if (payload.log) {
      appendLogEntry(payload.log);
    }

    if (payload.type === "done") {
      closeEventStream();
      const tone = payload.run?.status === "completed" ? "ok" : payload.run?.status === "failed" ? "error" : "warn";
      setStatus(`Execução ${runId} finalizada (${statusMeta(payload.run?.status).label}).`, tone);
      void refreshFiles();
      void refreshRuns();
      void refreshTables();
    }
  };

  es.onerror = () => {
    closeEventStream();
  };
}

function highlightSelectedRunRow() {
  for (const tr of els.runsTbody.querySelectorAll("tr[data-run-id]")) {
    tr.classList.toggle("is-selected", tr.dataset.runId === state.activeRunId);
  }
}

async function refreshFiles() {
  const res = await fetch("/api/files");
  if (!res.ok) return;
  const data = await res.json();
  const files = data.files || [];

  els.filesCountBadge.textContent = `${files.length} arquivo(s)`;
  els.filesTbody.replaceChildren();

  if (files.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "empty-cell";
    td.textContent = "Nenhum PDF enviado ainda.";
    tr.appendChild(td);
    els.filesTbody.appendChild(tr);
    return;
  }

  for (const f of files) {
    const tr = document.createElement("tr");

    const tdName = document.createElement("td");
    tdName.textContent = f.filename;

    const tdScope = document.createElement("td");
    const scopeBadge = document.createElement("span");
    const isArchived = f.scope === "processed";
    scopeBadge.className = `badge ${isArchived ? "badge-ok" : "badge-neutral"}`;
    scopeBadge.textContent = isArchived ? "Arquivado" : "Entrada";
    tdScope.appendChild(scopeBadge);

    const tdSize = document.createElement("td");
    tdSize.textContent = formatBytes(f.size_bytes);

    const tdHash = document.createElement("td");
    tdHash.textContent = f.sha256_short;

    const tdAct = document.createElement("td");
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-danger btn-sm";
    delBtn.textContent = "Remover";
    delBtn.setAttribute("aria-label", `Remover arquivo ${f.filename}`);
    delBtn.addEventListener("click", async () => {
      const scopeParam = encodeURIComponent(f.scope || "auto");
      const encodedPath = f.filename.split("/").map(encodeURIComponent).join("/");
      const delRes = await fetch(`/api/files/${encodedPath}?scope=${scopeParam}`, { method: "DELETE" });
      if (delRes.ok) {
        setStatus(`Arquivo ${f.filename} removido.`, "ok");
        await refreshFiles();
      } else {
        setStatus(`Não foi possível remover ${f.filename}.`, "error");
      }
    });
    tdAct.appendChild(delBtn);

    tr.append(tdName, tdScope, tdSize, tdHash, tdAct);
    els.filesTbody.appendChild(tr);
  }
}

async function refreshRuns(autoSelectLatest = false) {
  const res = await fetch("/api/runs");
  if (!res.ok) return;
  const data = await res.json();
  const runs = data.runs || [];
  state.runs = runs;

  els.runsCountBadge.textContent = `${runs.length} execução(ões)`;
  els.runsTbody.replaceChildren();

  if (runs.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.className = "empty-cell";
    td.textContent = "Nenhuma execução registrada.";
    tr.appendChild(td);
    els.runsTbody.appendChild(tr);
    return;
  }

  for (const run of runs) {
    const tr = document.createElement("tr");
    tr.dataset.runId = run.run_id;
    if (run.run_id === state.activeRunId) {
      tr.classList.add("is-selected");
    }

    const tdId = document.createElement("td");
    tdId.textContent = run.run_id;

    const tdStatus = document.createElement("td");
    tdStatus.appendChild(createBadge(run.status));

    const tdCount = document.createElement("td");
    tdCount.textContent = `${run.processed_files}/${run.total_files} (OK:${run.ok_count} E:${run.error_count})`;

    const tdStart = document.createElement("td");
    tdStart.textContent = formatIsoTime(run.started_at || run.created_at);

    const tdAct = document.createElement("td");
    const viewBtn = document.createElement("button");
    viewBtn.type = "button";
    viewBtn.className = "btn btn-secondary btn-sm";
    viewBtn.textContent = "Ver logs";
    viewBtn.setAttribute("aria-label", `Ver logs da execução ${run.run_id}`);
    viewBtn.addEventListener("click", () => watchRun(run.run_id));
    tdAct.appendChild(viewBtn);

    tr.append(tdId, tdStatus, tdCount, tdStart, tdAct);
    els.runsTbody.appendChild(tr);
  }

  if (autoSelectLatest && !state.activeRunId && runs.length > 0) {
    watchRun(runs[0].run_id);
  }
}

async function openTablePreview(tableName) {
  const res = await fetch(`/api/tables/${encodeURIComponent(tableName)}/preview?limit=50`);
  if (!res.ok) {
    setStatus(`Erro ao carregar prévia da tabela ${tableName}.`, "error");
    return;
  }
  const data = await res.json();
  els.previewTitle.textContent = `Prévia: ${data.table} (${data.rows.length} de ${data.total_rows} linhas)`;
  els.previewThead.replaceChildren();
  els.previewTbody.replaceChildren();

  const headTr = document.createElement("tr");
  for (const col of data.columns || []) {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = col;
    headTr.appendChild(th);
  }
  els.previewThead.appendChild(headTr);

  if (!data.rows || data.rows.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = Math.max((data.columns || []).length, 1);
    td.className = "empty-cell";
    td.textContent = "Tabela sem registros.";
    tr.appendChild(td);
    els.previewTbody.appendChild(tr);
  } else {
    for (const rowObj of data.rows) {
      const tr = document.createElement("tr");
      for (const col of data.columns) {
        const td = document.createElement("td");
        const val = rowObj[col];
        td.textContent = val === null || val === undefined ? "" : String(val);
        tr.appendChild(td);
      }
      els.previewTbody.appendChild(tr);
    }
  }

  els.previewSection.hidden = false;
  els.previewSection.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function refreshTables() {
  const res = await fetch("/api/tables");
  if (!res.ok) return;
  const manifest = await res.json();
  const tables = manifest.tabelas || {};
  const names = Object.keys(tables);

  els.tablesUpdatedAt.textContent = manifest.gerado_em
    ? `Atualizado em ${formatIsoTime(manifest.gerado_em)}`
    : "Ainda não gerado.";

  els.tablesTbody.replaceChildren();
  if (names.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4;
    td.className = "empty-cell";
    td.textContent = "Execute o pipeline para gerar os arquivos tabulares.";
    tr.appendChild(td);
    els.tablesTbody.appendChild(tr);
    return;
  }

  for (const name of names) {
    const info = tables[name];
    const tr = document.createElement("tr");

    const tdName = document.createElement("td");
    tdName.textContent = name;

    const tdRows = document.createElement("td");
    tdRows.textContent = String(info.linhas ?? 0);

    const tdCols = document.createElement("td");
    tdCols.textContent = String((info.colunas || []).length);

    const tdAct = document.createElement("td");
    const box = document.createElement("div");
    box.className = "cell-actions";

    const btnPrev = document.createElement("button");
    btnPrev.type = "button";
    btnPrev.className = "btn btn-secondary btn-sm";
    btnPrev.textContent = "Prévia";
    btnPrev.setAttribute("aria-label", `Visualizar prévia da tabela ${name}`);
    btnPrev.addEventListener("click", () => void openTablePreview(name));

    const linkCsv = document.createElement("a");
    linkCsv.className = "btn btn-secondary btn-sm";
    linkCsv.href = `/api/tables/${encodeURIComponent(name)}/download?fmt=csv`;
    linkCsv.textContent = "CSV";
    linkCsv.setAttribute("aria-label", `Baixar tabela ${name} em CSV`);

    const linkParquet = document.createElement("a");
    linkParquet.className = "btn btn-secondary btn-sm";
    linkParquet.href = `/api/tables/${encodeURIComponent(name)}/download?fmt=parquet`;
    linkParquet.textContent = "Parquet";
    linkParquet.setAttribute("aria-label", `Baixar tabela ${name} em Parquet`);

    box.append(btnPrev, linkCsv, linkParquet);
    tdAct.appendChild(box);

    tr.append(tdName, tdRows, tdCols, tdAct);
    els.tablesTbody.appendChild(tr);
  }
}

async function triggerRun(sourceDirOverride = null) {
  const triggerBtn = sourceDirOverride !== null ? els.btnScanFolder : els.btnRunNow;
  triggerBtn.disabled = true;
  try {
    const payload = {
      enable_ocr: els.optOcr.checked,
      force_docling: els.optForce.checked,
      device: "auto",
      pdf_password: els.pdfPassword.value || null,
      source_dir: sourceDirOverride,
      move_source_files: els.optMoveSource ? els.optMoveSource.checked : true,
    };
    const res = await fetch("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      setStatus(data.detail || "Falha ao iniciar execução.", "error");
      return;
    }
    setStatus(`Execução ${data.run.run_id} iniciada.`, "ok");
    await refreshRuns();
    watchRun(data.run.run_id);
  } finally {
    triggerBtn.disabled = false;
  }
}

els.pdfInput.addEventListener("change", updateSelectedFilesSummary);

els.dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  els.dropzone.classList.add("is-dragover");
});

els.dropzone.addEventListener("dragleave", () => {
  els.dropzone.classList.remove("is-dragover");
});

els.dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  els.dropzone.classList.remove("is-dragover");
  if (e.dataTransfer?.files?.length) {
    els.pdfInput.files = e.dataTransfer.files;
    updateSelectedFilesSummary();
  }
});

els.uploadForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const files = els.pdfInput.files;
  const folder = (els.sourceDirInput?.value || "").trim();

  // Se o usuário informou uma pasta local e não escolheu arquivos avulsos, inicia a verificação da pasta direto
  if ((!files || files.length === 0) && folder) {
    await triggerRun(folder);
    return;
  }

  if (!files || files.length === 0) {
    setStatus("Selecione pelo menos um arquivo PDF ou informe o caminho de uma pasta local.", "warn");
    els.pdfInput.focus();
    return;
  }

  els.btnUpload.disabled = true;
  try {
    const formData = new FormData();
    for (const file of files) {
      formData.append("files", file);
    }
    formData.append("auto_run", String(els.optAutoRun.checked));
    formData.append("enable_ocr", String(els.optOcr.checked));
    formData.append("force_docling", String(els.optForce.checked));
    if (els.pdfPassword.value) {
      formData.append("pdf_password", els.pdfPassword.value);
    }

    const res = await fetch("/api/files/upload", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) {
      setStatus(data.detail || "Erro ao enviar arquivos PDF.", "error");
      return;
    }

    const savedCount = (data.saved || []).length;
    const rejectedCount = (data.rejected || []).length;
    let msg = `${savedCount} arquivo(s) enviado(s) com sucesso.`;
    if (rejectedCount > 0) {
      msg += ` ${rejectedCount} rejeitado(s).`;
    }
    setStatus(msg, rejectedCount > 0 ? "warn" : "ok");

    els.pdfInput.value = "";
    updateSelectedFilesSummary();
    await refreshFiles();
    await refreshRuns();

    if (data.run?.run_id) {
      watchRun(data.run.run_id);
    }
  } finally {
    els.btnUpload.disabled = false;
  }
});

els.btnRunNow.addEventListener("click", () => {
  const folder = (els.sourceDirInput?.value || "").trim() || null;
  void triggerRun(folder);
});

els.btnScanFolder.addEventListener("click", () => {
  const folder = (els.sourceDirInput.value || "").trim();
  if (!folder) {
    setStatus("Informe o caminho da pasta local antes de iniciar a verificação.", "warn");
    els.sourceDirInput.focus();
    return;
  }
  void triggerRun(folder);
});

els.btnCopyLogs.addEventListener("click", () => {
  void copyActiveLogs();
});

els.btnTogglePassword.addEventListener("click", () => {
  const showing = els.pdfPassword.type === "text";
  els.pdfPassword.type = showing ? "password" : "text";
  els.btnTogglePassword.setAttribute("aria-pressed", String(!showing));
  els.btnTogglePassword.setAttribute(
    "aria-label",
    showing ? "Mostrar senha dos PDFs" : "Ocultar senha dos PDFs"
  );
  els.btnTogglePassword.textContent = showing ? "Mostrar" : "Ocultar";
});

els.btnRefreshAll.addEventListener("click", async () => {
  await Promise.all([refreshFiles(), refreshRuns(), refreshTables()]);
  setStatus("Painel atualizado.", "ok");
});

els.btnClosePreview.addEventListener("click", () => {
  els.previewSection.hidden = true;
});

async function bootstrap() {
  await Promise.all([refreshFiles(), refreshRuns(true), refreshTables()]);
}

void bootstrap();
