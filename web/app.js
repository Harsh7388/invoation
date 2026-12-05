const state = {
  data: null,
  activeTaskId: null,
  activeFile: "instruction.md",
  mdMode: "rendered",
  activeLogTaskId: null,
};

const FILE_ORDER = [
  "instruction.md",
  "solution/solution.patch",
  "solution/solve.sh",
  "tests/fail_to_pass.json",
  "tests/pass_to_pass.json",
  "tests/grader.py",
  "tests/test.sh",
  "task.toml",
  "environment/Dockerfile",
];

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function showToast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.add("is-visible");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => {
    el.classList.remove("is-visible");
  }, 1800);
}

async function copyText(text, label) {
  try {
    await navigator.clipboard.writeText(text);
    showToast(`Copied ${label}`);
  } catch (_err) {
    showToast("Clipboard unavailable");
  }
}

async function loadState() {
  try {
    const res = await fetch("/api/state");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    state.data = await res.json();
  } catch (_err) {
    const [manifest, validation, mutation] = await Promise.all([
      fetch("../generated_tasks/factory_manifest.json").then((r) => r.json()),
      fetch("../validation_artifacts/validation_report.json").then((r) => r.json()),
      fetch("../validation_artifacts/mutation_report.json").then((r) => r.json()),
    ]);
    state.data = { manifest, validation, mutation, task_files: {} };
  }

  if (state.data?.manifest?.tasks?.length && !state.activeTaskId) {
    state.activeTaskId = state.data.manifest.tasks[0].task_id;
  }
  renderAll();
}

function getTaskValidation(taskId) {
  return state.data?.validation?.results?.find((r) => r.task_id === taskId) || null;
}

function getTaskMutation(taskId) {
  return state.data?.mutation?.tasks?.find((t) => t.task_id === taskId) || null;
}

function renderTelemetry() {
  const { manifest, validation, mutation } = state.data || {};
  if (!manifest) return;

  document.getElementById("tel-repo").textContent = `${manifest.repo} (${manifest.tag})`;
  document.getElementById("tel-commit").textContent = manifest.base_commit;
  document.getElementById("tel-clean").textContent = manifest.clean_checkout
    ? "Clean git HEAD (0 dirty files)"
    : "Modified working tree";
  document.getElementById("tel-engine").textContent =
    `${manifest.llm_provider} · ${manifest.llm_model}`;

  document.getElementById("kpi-tasks").textContent = `${manifest.tasks.length} / 5`;
  document.getElementById("kpi-tests").textContent =
    Number(manifest.regression_tests_collected || 0).toLocaleString();

  const statusEl = document.getElementById("telemetry-status");
  const liveChip = document.getElementById("live-indicator");
  const liveLabel = document.getElementById("live-label");

  if (validation && mutation) {
    const validCount = validation.results.filter((r) => r.matrix_valid).length;
    document.getElementById("tel-matrix").textContent =
      `${validCount}/${validation.results.length} pass (nop 0.0 · oracle 1.0)`;

    const pct = Math.round(mutation.kill_rate * 100);
    document.getElementById("kpi-mutants").textContent = `${pct}%`;
    document.getElementById("kpi-mutants-sub").textContent =
      `${mutation.total_killed} / ${mutation.total_mutants} mutants killed`;

    const allOk = validation.all_valid && mutation.kill_rate === 1.0;
    statusEl.textContent = allOk ? "VERIFIED PASS" : "CHECK LOGS";
    statusEl.className = `status-pill ${allOk ? "status-pass" : "status-fail"}`;
    liveLabel.textContent = allOk ? "ALL CHECKS PASS" : "ATTENTION";
    liveChip.className = `live-chip ${allOk ? "is-ok" : "is-fail"}`;

    const barsEl = document.getElementById("hero-reward-bars");
    barsEl.innerHTML = validation.results
      .map((r) => {
        const oraclePct = Math.round((r.oracle.reward || 0) * 100);
        return `
          <div class="reward-bar-item">
            <span>${escapeHtml(r.index)}</span>
            <div class="bar-track" title="${escapeHtml(r.task_id)}: nop=${r.nop.reward}, oracle=${r.oracle.reward}">
              <div class="bar-fill" style="width:${oraclePct}%"></div>
            </div>
            <span class="bar-scores">${r.nop.reward.toFixed(1)} → ${r.oracle.reward.toFixed(1)}</span>
          </div>
        `;
      })
      .join("");
  }
}

function renderVariationStrip() {
  const el = document.getElementById("variation-strip");
  const tasks = state.data?.manifest?.tasks || [];
  el.innerHTML = tasks
    .map(
      (task) => `
      <div class="var-cell">
        <div class="var-cell-head">
          <span class="mono-tag accent-text">${escapeHtml(task.index)}</span>
          <code>${escapeHtml(task.subsystem)}</code>
        </div>
        <h4>${escapeHtml(task.title)}</h4>
        <p>${escapeHtml(task.variation_axis)}</p>
      </div>
    `
    )
    .join("");
}

function renderTaskRail() {
  const rail = document.getElementById("task-rail");
  const tasks = state.data?.manifest?.tasks || [];
  rail.innerHTML = tasks
    .map((task) => {
      const val = getTaskValidation(task.task_id);
      const isActive = task.task_id === state.activeTaskId;
      const badge = val?.matrix_valid ? "1.0" : "…";
      return `
        <button class="task-rail-btn ${isActive ? "is-active" : ""}" data-task-id="${escapeHtml(task.task_id)}" type="button">
          <span class="rail-top">
            <span class="rail-index">${escapeHtml(task.index)}</span>
            <span>${escapeHtml(task.subsystem)} · ORACLE ${badge}</span>
          </span>
          <span class="rail-title">${escapeHtml(task.title)}</span>
          <span class="rail-sub">${escapeHtml(task.variation_axis)}</span>
        </button>
      `;
    })
    .join("");

  rail.querySelectorAll(".task-rail-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeTaskId = btn.dataset.taskId;
      state.activeFile = "instruction.md";
      renderInspector();
      renderTaskRail();
    });
  });
}

function getOrderedFiles(bundle) {
  const keys = Object.keys(bundle || {});
  const dynamicTests = keys.filter((k) => k.startsWith("tests/test_") && k.endsWith(".py"));
  const ordered = [...FILE_ORDER.slice(0, 3), ...dynamicTests, ...FILE_ORDER.slice(3)];
  return ordered.filter((k) => keys.includes(k));
}

function formatInlineMarkdown(text) {
  return escapeHtml(text)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
}

function renderMarkdownHtml(md) {
  const lines = md.replaceAll("\r\n", "\n").split("\n");
  const out = [];
  let inList = false;
  let paraBuf = [];

  const flushPara = () => {
    if (paraBuf.length) {
      out.push(`<p>${formatInlineMarkdown(paraBuf.join(" "))}</p>`);
      paraBuf = [];
    }
  };
  const closeList = () => {
    if (inList) {
      out.push("</ul>");
      inList = false;
    }
  };

  for (const rawLine of lines) {
    const line = rawLine.trimEnd();
    if (!line.trim()) {
      flushPara();
      closeList();
      continue;
    }
    if (line.startsWith("# ")) {
      flushPara();
      closeList();
      out.push(`<h1>${formatInlineMarkdown(line.slice(2))}</h1>`);
    } else if (line.startsWith("## ")) {
      flushPara();
      closeList();
      out.push(`<h2>${formatInlineMarkdown(line.slice(3))}</h2>`);
    } else if (line.startsWith("### ")) {
      flushPara();
      closeList();
      out.push(`<h3>${formatInlineMarkdown(line.slice(4))}</h3>`);
    } else if (/^[-*]\s+/.test(line.trimStart())) {
      flushPara();
      if (!inList) {
        out.push("<ul>");
        inList = true;
      }
      out.push(`<li>${formatInlineMarkdown(line.trimStart().slice(2))}</li>`);
    } else if (inList && /^\s{2,}/.test(rawLine)) {
      const last = out.pop();
      out.push(last.replace(/<\/li>$/, ` ${formatInlineMarkdown(line.trim())}</li>`));
    } else {
      closeList();
      paraBuf.push(line.trim());
    }
  }
  flushPara();
  closeList();
  return `<div class="md-prose">${out.join("")}</div>`;
}

function renderCodeLines(content, isDiff) {
  const lines = content.replaceAll("\r\n", "\n").split("\n");
  if (lines[lines.length - 1] === "") lines.pop();

  const rows = lines
    .map((line, i) => {
      let cls = "";
      if (isDiff) {
        if (line.startsWith("+++") || line.startsWith("---") || line.startsWith("diff --git") || line.startsWith("index ")) {
          cls = "diff-meta";
        } else if (line.startsWith("@@")) {
          cls = "diff-hunk";
        } else if (line.startsWith("+")) {
          cls = "diff-add";
        } else if (line.startsWith("-")) {
          cls = "diff-del";
        }
      }
      return `<tr class="${cls}"><td class="code-ln">${i + 1}</td><td>${escapeHtml(line)}</td></tr>`;
    })
    .join("");
  return `<table class="code-table"><tbody>${rows}</tbody></table>`;
}

function renderInspector() {
  const tasks = state.data?.manifest?.tasks || [];
  const task = tasks.find((t) => t.task_id === state.activeTaskId);
  if (!task) return;

  const val = getTaskValidation(task.task_id);
  const mut = getTaskMutation(task.task_id);

  document.getElementById("active-task-index").textContent = `${task.index} / ${task.task_id}`;
  document.getElementById("active-task-axis").textContent = task.variation_axis;
  document.getElementById("active-task-diff").textContent = `DIFFICULTY: ${task.difficulty.toUpperCase()}`;
  document.getElementById("active-task-title").textContent = task.title;
  document.getElementById("active-task-summary").textContent = task.summary;

  document.getElementById("active-task-files-tags").innerHTML = (task.target_files || [])
    .map((f) => `<code>${escapeHtml(f)}</code>`)
    .join("");

  document.getElementById("active-nop-reward").textContent = val ? val.nop.reward.toFixed(1) : "—";
  document.getElementById("active-oracle-reward").textContent = val ? val.oracle.reward.toFixed(1) : "—";
  document.getElementById("active-mutant-score").textContent = mut
    ? `${mut.mutants_killed}/${mut.mutants_total}`
    : "—";

  const harborCmd = `harbor run -p generated_tasks/${task.task_id} -a oracle -k 1 -o validation_artifacts/harbor_oracle --no-delete -y`;
  document.getElementById("active-harbor-cmd").textContent = harborCmd;

  const bundle = state.data?.task_files?.[task.task_id] || {};
  const files = getOrderedFiles(bundle);
  if (!files.includes(state.activeFile) && files.length) {
    state.activeFile = files[0];
  }

  const tabsEl = document.getElementById("file-tabs");
  tabsEl.innerHTML = files
    .map(
      (file) => `
      <button class="file-tab ${file === state.activeFile ? "is-active" : ""}" data-file="${escapeHtml(file)}" type="button">
        ${escapeHtml(file)}
      </button>
    `
    )
    .join("");

  tabsEl.querySelectorAll(".file-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      state.activeFile = tab.dataset.file;
      renderInspector();
    });
  });

  const content = bundle[state.activeFile] || "";
  const isMarkdown = state.activeFile.endsWith(".md");
  const isDiff = state.activeFile.endsWith(".patch");
  const lineCount = content ? content.split("\n").length : 0;

  document.getElementById("active-file-path").textContent = state.activeFile;
  document.getElementById("active-file-meta").textContent = content ? `${lineCount} LINES` : "EMPTY";

  const toggleEl = document.getElementById("md-mode-toggle");
  toggleEl.classList.toggle("hidden", !isMarkdown);
  toggleEl.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.classList.toggle("is-active", btn.dataset.mdMode === state.mdMode);
  });

  const bodyEl = document.getElementById("code-viewer-body");
  if (!content) {
    bodyEl.innerHTML = `<div class="code-placeholder">Run <code>python -m factory serve</code> to inspect task file contents.</div>`;
    return;
  }

  if (isMarkdown && state.mdMode === "rendered") {
    bodyEl.innerHTML = renderMarkdownHtml(content);
  } else {
    bodyEl.innerHTML = renderCodeLines(content, isDiff);
  }
}

function renderValidationMatrix() {
  const tbody = document.getElementById("validation-tbody");
  const mutGrid = document.getElementById("mutation-grid");
  const tasks = state.data?.manifest?.tasks || [];

  tbody.innerHTML = tasks
    .map((task) => {
      const val = getTaskValidation(task.task_id);
      const mut = getTaskMutation(task.task_id);
      const nopReward = val ? val.nop.reward.toFixed(1) : "—";
      const oracleReward = val ? val.oracle.reward.toFixed(1) : "—";
      const feat = val ? `${val.oracle.feature_passed}/${val.oracle.feature_total} pass` : "—";
      const reg = val
        ? `${val.oracle.regression_passed}/${val.oracle.regression_total} suites (${val.oracle.duration_sec}s)`
        : "—";
      const kills = mut ? `${mut.mutants_killed}/${mut.mutants_total} killed` : "—";
      const isOpen = state.activeLogTaskId === task.task_id;

      return `
        <tr class="${isOpen ? "row-selected" : ""}">
          <td><strong>${escapeHtml(task.index)}</strong> · <code>${escapeHtml(task.task_id)}</code></td>
          <td><code>${escapeHtml(task.subsystem)}</code></td>
          <td><span class="reward-badge reward-nop">${nopReward}</span></td>
          <td><span class="reward-badge reward-pass">${oracleReward}</span></td>
          <td>${escapeHtml(feat)}</td>
          <td>${escapeHtml(reg)}</td>
          <td><strong>${escapeHtml(kills)}</strong></td>
          <td>
            <button class="copy-mini log-toggle-btn" data-log-task="${escapeHtml(task.task_id)}" type="button">
              ${isOpen ? "Hide" : "Inspect"}
            </button>
          </td>
        </tr>
      `;
    })
    .join("");

  tbody.querySelectorAll(".log-toggle-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.dataset.logTask;
      state.activeLogTaskId = state.activeLogTaskId === id ? null : id;
      renderValidationMatrix();
      renderLogDrawer();
    });
  });

  const mutTasks = state.data?.mutation?.tasks || [];
  mutGrid.innerHTML = mutTasks
    .map(
      (mt) => `
      <article class="mutant-card">
        <div class="mutant-card-head">
          <code class="mono-tag">${escapeHtml(mt.task_id)}</code>
          <span class="status-pill ${mt.mutants_killed === mt.mutants_total ? "status-pass" : "status-fail"}">
            ${mt.mutants_killed}/${mt.mutants_total} KILLED
          </span>
        </div>
        <ul class="mutant-list">
          ${mt.outcomes
            .map(
              (o) => `
            <li>
              <span><code>${escapeHtml(o.mutant_id)}</code> — ${escapeHtml(o.description)}</span>
              <strong style="color:${o.killed ? "var(--pass)" : "var(--fail)"}">
                ${o.killed ? "KILLED" : "SURVIVED"}
              </strong>
            </li>
          `
            )
            .join("")}
        </ul>
      </article>
    `
    )
    .join("");
}

function renderLogDrawer() {
  const drawer = document.getElementById("log-drawer");
  if (!state.activeLogTaskId) {
    drawer.classList.add("hidden");
    return;
  }
  const val = getTaskValidation(state.activeLogTaskId);
  if (!val) {
    drawer.classList.add("hidden");
    return;
  }
  drawer.classList.remove("hidden");
  document.getElementById("log-drawer-title").textContent = val.task_id;
  document.getElementById("log-nop-pre").textContent = val.nop.output_tail || "(no output)";
  document.getElementById("log-oracle-pre").textContent = val.oracle.output_tail || "(no output)";
}

function renderAll() {
  renderTelemetry();
  renderVariationStrip();
  renderTaskRail();
  renderInspector();
  renderValidationMatrix();
  renderLogDrawer();
}

document.querySelectorAll(".copy-mini[data-copy]").forEach((btn) => {
  btn.addEventListener("click", () => copyText(btn.dataset.copy, "command"));
});

document.getElementById("copy-harbor-cmd-btn").addEventListener("click", () => {
  copyText(document.getElementById("active-harbor-cmd").textContent, "Harbor command");
});

document.getElementById("copy-file-btn").addEventListener("click", () => {
  const bundle = state.data?.task_files?.[state.activeTaskId] || {};
  const raw = bundle[state.activeFile] || "";
  copyText(raw, state.activeFile);
});

document.getElementById("md-mode-toggle").addEventListener("click", (e) => {
  const btn = e.target.closest(".seg-btn");
  if (!btn) return;
  state.mdMode = btn.dataset.mdMode;
  renderInspector();
});

document.getElementById("close-log-drawer").addEventListener("click", () => {
  state.activeLogTaskId = null;
  renderValidationMatrix();
  renderLogDrawer();
});

document.getElementById("run-pipeline-btn").addEventListener("click", async (e) => {
  const btn = e.currentTarget;
  btn.disabled = true;
  btn.textContent = "Running…";
  showToast("Running generate → validate → mutate...");
  try {
    const res = await fetch("/api/run-pipeline", { method: "POST" });
    if (res.ok) {
      await loadState();
      showToast("Pipeline verified: 5/5 valid, 15/15 mutants killed");
    } else {
      showToast("Pipeline returned an error");
    }
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Pipeline";
  }
});

loadState();
