const state = {
  mode: "text",
  selectedFile: null,
  previewUrl: null,
  lastPayload: null,
  history: [],
};

const els = {
  healthPill: document.getElementById("health-pill"),
  healthText: document.getElementById("health-text"),
  themeToggle: document.getElementById("theme-toggle"),
  tabText: document.getElementById("tab-text"),
  tabImage: document.getElementById("tab-image"),
  panelText: document.getElementById("panel-text"),
  panelImage: document.getElementById("panel-image"),
  form: document.getElementById("schedule-form"),
  textInput: document.getElementById("text-input"),
  charCount: document.getElementById("char-count"),
  dropzone: document.getElementById("dropzone"),
  fileInput: document.getElementById("file-input"),
  dropzonePlaceholder: document.getElementById("dropzone-placeholder"),
  imagePreviewWrap: document.getElementById("image-preview-wrap"),
  imagePreview: document.getElementById("image-preview"),
  imageFilename: document.getElementById("image-filename"),
  clearImageBtn: document.getElementById("clear-image-btn"),
  timezoneSelect: document.getElementById("timezone-select"),
  submitBtn: document.getElementById("submit-btn"),
  submitSpinner: document.getElementById("submit-spinner"),
  submitLabel: document.getElementById("submit-label"),
  historySection: document.getElementById("history-section"),
  historyList: document.getElementById("history-list"),
  clearHistoryBtn: document.getElementById("clear-history-btn"),
  emptyState: document.getElementById("empty-state"),
  errorBanner: document.getElementById("error-banner"),
  errorTitle: document.getElementById("error-title"),
  errorDetail: document.getElementById("error-detail"),
  resultContainer: document.getElementById("result-container"),
  finalCard: document.getElementById("final-card"),
  statusBadge: document.getElementById("status-badge"),
  latencyBadge: document.getElementById("latency-badge"),
  appointmentGrid: document.getElementById("appointment-grid"),
  apptDepartment: document.getElementById("appt-department"),
  apptDate: document.getElementById("appt-date"),
  apptTime: document.getElementById("appt-time"),
  apptTz: document.getElementById("appt-tz"),
  clarificationBox: document.getElementById("clarification-box"),
  clarificationMessage: document.getElementById("clarification-message"),
  missingFieldsRow: document.getElementById("missing-fields-row"),
  step1Conf: document.getElementById("step1-conf"),
  step1Bar: document.getElementById("step1-bar"),
  step1Text: document.getElementById("step1-text"),
  step2Conf: document.getElementById("step2-conf"),
  step2Bar: document.getElementById("step2-bar"),
  step2Dept: document.getElementById("step2-dept"),
  step2Date: document.getElementById("step2-date"),
  step2Time: document.getElementById("step2-time"),
  step3Conf: document.getElementById("step3-conf"),
  step3Bar: document.getElementById("step3-bar"),
  step3Date: document.getElementById("step3-date"),
  step3Time: document.getElementById("step3-time"),
  step3Tz: document.getElementById("step3-tz"),
  rawJson: document.getElementById("raw-json"),
  copyJsonBtn: document.getElementById("copy-json-btn"),
};

function initTheme() {
  const saved = localStorage.getItem("scheduler-theme");
  const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
  const theme = saved || (prefersDark ? "dark" : "light");
  document.documentElement.setAttribute("data-theme", theme);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute("data-theme") || "light";
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("scheduler-theme", next);
}

async function checkHealth() {
  try {
    const res = await fetch("/health");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();

    els.healthPill.classList.remove("health-loading", "healthy", "degraded", "offline");
    if (data.status === "healthy") {
      els.healthPill.classList.add("healthy");
      els.healthText.textContent = `${data.model} · Ready`;
    } else {
      els.healthPill.classList.add("degraded");
      els.healthText.textContent = "API key missing";
    }

    const defaultOpt = els.timezoneSelect.querySelector('option[value=""]');
    if (defaultOpt && data.default_timezone) {
      defaultOpt.textContent = `Server Default (${data.default_timezone})`;
    }
  } catch {
    els.healthPill.classList.remove("health-loading", "healthy", "degraded");
    els.healthPill.classList.add("offline");
    els.healthText.textContent = "Server unreachable";
  }
}

function setMode(mode) {
  state.mode = mode;
  const isText = mode === "text";

  els.tabText.classList.toggle("active", isText);
  els.tabText.setAttribute("aria-selected", String(isText));
  els.panelText.classList.toggle("hidden", !isText);

  els.tabImage.classList.toggle("active", !isText);
  els.tabImage.setAttribute("aria-selected", String(!isText));
  els.panelImage.classList.toggle("hidden", isText);

  hideError();
}

function updateCharCount() {
  els.charCount.textContent = `${els.textInput.value.length} / 2000`;
}

function setSelectedFile(file) {
  if (state.previewUrl) {
    URL.revokeObjectURL(state.previewUrl);
    state.previewUrl = null;
  }

  state.selectedFile = file || null;
  if (!file) {
    els.fileInput.value = "";
    els.imagePreview.removeAttribute("src");
    els.imageFilename.textContent = "";
    els.imagePreviewWrap.classList.add("hidden");
    els.dropzonePlaceholder.classList.remove("hidden");
    return;
  }

  state.previewUrl = URL.createObjectURL(file);
  els.imagePreview.src = state.previewUrl;
  const sizeKb = Math.max(1, Math.round(file.size / 1024));
  els.imageFilename.textContent = `${file.name} (${sizeKb} KB)`;
  els.dropzonePlaceholder.classList.add("hidden");
  els.imagePreviewWrap.classList.remove("hidden");
}

function setLoading(isLoading) {
  els.submitBtn.disabled = isLoading;
  els.submitSpinner.classList.toggle("hidden", !isLoading);
  els.submitLabel.textContent = isLoading ? "Parsing…" : "Parse Appointment";
}

function showError(title, detail) {
  els.emptyState.classList.add("hidden");
  els.errorTitle.textContent = title;
  els.errorDetail.textContent = detail;
  els.errorBanner.classList.remove("hidden");
}

function hideError() {
  els.errorBanner.classList.add("hidden");
}

function formatNullable(value) {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

function setConfidence(labelEl, barEl, value) {
  const pct = Math.max(0, Math.min(100, Math.round((Number(value) || 0) * 100)));
  labelEl.textContent = `${pct}%`;
  barEl.style.width = `${pct}%`;
}

function renderResult(data, processMs) {
  state.lastPayload = data;
  hideError();
  els.emptyState.classList.add("hidden");
  els.resultContainer.classList.remove("hidden");

  const finalOut = data.final_output;
  const isOk = finalOut.status === "ok" && finalOut.appointment;

  els.finalCard.classList.toggle("status-ok", Boolean(isOk));
  els.finalCard.classList.toggle("status-warn", !isOk);

  els.statusBadge.textContent = isOk ? "Appointment Ready" : "Needs Clarification";
  els.statusBadge.className = `badge ${isOk ? "badge-ok" : "badge-warn"}`;
  els.latencyBadge.textContent = processMs ? `${processMs} ms` : "";

  if (isOk) {
    els.appointmentGrid.classList.remove("hidden");
    els.clarificationBox.classList.add("hidden");
    els.apptDepartment.textContent = finalOut.appointment.department;
    els.apptDate.textContent = finalOut.appointment.date;
    els.apptTime.textContent = finalOut.appointment.time;
    els.apptTz.textContent = finalOut.appointment.tz;
  } else {
    els.appointmentGrid.classList.add("hidden");
    els.clarificationBox.classList.remove("hidden");
    els.clarificationMessage.textContent =
      finalOut.message || "Additional details are required to schedule this appointment.";
    els.missingFieldsRow.replaceChildren();
    for (const field of finalOut.missing_fields || []) {
      const pill = document.createElement("span");
      pill.className = "missing-pill";
      pill.textContent = `Missing: ${field}`;
      els.missingFieldsRow.appendChild(pill);
    }
  }

  // Step 1
  setConfidence(els.step1Conf, els.step1Bar, data.step1_ocr.confidence);
  els.step1Text.textContent = formatNullable(data.step1_ocr.raw_text);

  // Step 2
  setConfidence(els.step2Conf, els.step2Bar, data.step2_entities.entities_confidence);
  els.step2Dept.textContent = formatNullable(data.step2_entities.entities.department);
  els.step2Date.textContent = formatNullable(data.step2_entities.entities.date_phrase);
  els.step2Time.textContent = formatNullable(data.step2_entities.entities.time_phrase);

  // Step 3
  setConfidence(els.step3Conf, els.step3Bar, data.step3_normalization.normalization_confidence);
  els.step3Date.textContent = formatNullable(data.step3_normalization.normalized.date);
  els.step3Time.textContent = formatNullable(data.step3_normalization.normalized.time);
  els.step3Tz.textContent = formatNullable(data.step3_normalization.normalized.tz);

  // Raw JSON
  els.rawJson.textContent = JSON.stringify(data, null, 2);
}

function addHistoryEntry(label, payload, processMs) {
  state.history.unshift({ label, payload, processMs });
  if (state.history.length > 6) {
    state.history.pop();
  }
  renderHistory();
}

function renderHistory() {
  els.historySection.classList.toggle("hidden", state.history.length === 0);
  els.historyList.replaceChildren();

  state.history.forEach((entry) => {
    const li = document.createElement("li");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "history-item";

    const labelSpan = document.createElement("span");
    labelSpan.className = "truncate";
    labelSpan.textContent = entry.label;

    const statusSpan = document.createElement("span");
    statusSpan.className = "muted";
    statusSpan.textContent = entry.payload.final_output.status === "ok" ? "OK" : "Clarify";

    btn.append(labelSpan, statusSpan);
    btn.addEventListener("click", () => renderResult(entry.payload, entry.processMs));
    li.appendChild(btn);
    els.historyList.appendChild(li);
  });
}

async function handleSubmit(event) {
  event.preventDefault();
  hideError();

  const timezone = els.timezoneSelect.value || null;
  let response;
  let historyLabel = "";

  setLoading(true);
  try {
    if (state.mode === "text") {
      const text = els.textInput.value.trim();
      if (!text) {
        showError("Input Required", "Please enter an appointment request before submitting.");
        return;
      }
      historyLabel = text;
      const body = timezone ? { text, timezone } : { text };
      response = await fetch("/api/v1/schedule/text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
    } else {
      if (!state.selectedFile) {
        showError("Image Required", "Please choose or drop an image file first.");
        return;
      }
      historyLabel = `🖼️ ${state.selectedFile.name}`;
      const formData = new FormData();
      formData.append("file", state.selectedFile);
      if (timezone) {
        formData.append("timezone", timezone);
      }
      response = await fetch("/api/v1/schedule/image", {
        method: "POST",
        body: formData,
      });
    }

    const processMs = response.headers.get("X-Process-Time-Ms");
    const payload = await response.json().catch(() => null);

    if (!response.ok) {
      const detail =
        (payload && (typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail))) ||
        `Server returned HTTP ${response.status}.`;
      showError(`Error (${response.status})`, detail);
      return;
    }

    renderResult(payload, processMs);
    addHistoryEntry(historyLabel, payload, processMs);
  } catch (err) {
    showError("Network Error", err instanceof Error ? err.message : "Could not reach the server.");
  } finally {
    setLoading(false);
  }
}

// Event Wiring
els.themeToggle.addEventListener("click", toggleTheme);
els.tabText.addEventListener("click", () => setMode("text"));
els.tabImage.addEventListener("click", () => setMode("image"));
els.textInput.addEventListener("input", updateCharCount);
els.form.addEventListener("submit", handleSubmit);

els.textInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    els.form.requestSubmit();
  }
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    setMode("text");
    els.textInput.value = chip.dataset.example || "";
    updateCharCount();
    els.textInput.focus();
  });
});

els.dropzone.addEventListener("click", (event) => {
  if (event.target === els.clearImageBtn) return;
  els.fileInput.click();
});

els.dropzone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    els.fileInput.click();
  }
});

els.fileInput.addEventListener("change", () => {
  if (els.fileInput.files && els.fileInput.files[0]) {
    setSelectedFile(els.fileInput.files[0]);
  }
});

els.clearImageBtn.addEventListener("click", (event) => {
  event.stopPropagation();
  setSelectedFile(null);
});

els.dropzone.addEventListener("dragover", (event) => {
  event.preventDefault();
  els.dropzone.classList.add("dragover");
});

els.dropzone.addEventListener("dragleave", () => {
  els.dropzone.classList.remove("dragover");
});

els.dropzone.addEventListener("drop", (event) => {
  event.preventDefault();
  els.dropzone.classList.remove("dragover");
  const file = event.dataTransfer && event.dataTransfer.files[0];
  if (file) {
    setSelectedFile(file);
  }
});

els.clearHistoryBtn.addEventListener("click", () => {
  state.history = [];
  renderHistory();
});

els.copyJsonBtn.addEventListener("click", async (event) => {
  event.preventDefault();
  event.stopPropagation();
  if (!state.lastPayload) return;
  try {
    await navigator.clipboard.writeText(JSON.stringify(state.lastPayload, null, 2));
    const original = els.copyJsonBtn.textContent;
    els.copyJsonBtn.textContent = "Copied!";
    setTimeout(() => {
      els.copyJsonBtn.textContent = original;
    }, 1500);
  } catch {
    showError("Copy Failed", "Could not copy JSON to clipboard.");
  }
});

initTheme();
updateCharCount();
checkHealth();
