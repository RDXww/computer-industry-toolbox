/*
 * Builder Studio（代码工坊）前端逻辑。
 * 纯函数（validateFileName/splitArgs/buildArtifactUrl/formatBytes/classifyLogLine）
 * 在 Node 下通过 module.exports 暴露给 tests/js 单测；DOM 逻辑仅在浏览器执行。
 * 安全：所有用户/服务端文本均经 textContent 渲染，绝不拼 innerHTML。
 */
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.BuilderStudio = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const DRAFT_KEY = "toolbox.builder.draft.v1";
  const THEME_KEY = "toolbox.theme";
  const MAX_LOG_LINES = 3000;

  // ---------------------------------------------------------------------
  // 纯函数（Node 可测）
  // ---------------------------------------------------------------------

  const ILLEGAL_CHAR_RE = /[<>:"|?*\x00-\x1f]/;
  const RESERVED_STEM_RE = /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i;
  const FORBIDDEN_SUFFIXES = new Set([
    ".o", ".obj", ".exe", ".dll", ".so", ".a", ".lib", ".d",
    ".pyc", ".class", ".jar", ".wasm",
  ]);

  function validateFileName(raw) {
    if (typeof raw !== "string") return { ok: false, reason: "invalid" };
    const name = raw.replace(/\\/g, "/").trim();
    if (!name) return { ok: false, reason: "empty" };
    if (name.length > 180) return { ok: false, reason: "invalid" };
    if (name.charAt(0) === "/" || /^[A-Za-z]:/.test(name)) {
      return { ok: false, reason: "invalid" };
    }
    const parts = name.split("/");
    for (const part of parts) {
      if (!part || part === "." || part === "..") return { ok: false, reason: "invalid" };
      if (part.length > 120) return { ok: false, reason: "invalid" };
      if (ILLEGAL_CHAR_RE.test(part)) return { ok: false, reason: "invalid" };
      const stem = part.split(".", 1)[0];
      if (RESERVED_STEM_RE.test(stem)) return { ok: false, reason: "reserved" };
    }
    const base = parts[parts.length - 1].toLowerCase();
    if (base === "makefile" || base === "gnumakefile") {
      return { ok: false, reason: "reserved" };
    }
    if (parts.indexOf("__pycache__") !== -1) return { ok: false, reason: "forbidden" };
    const dot = base.lastIndexOf(".");
    const suffix = dot >= 0 ? base.slice(dot) : "";
    if (FORBIDDEN_SUFFIXES.has(suffix)) return { ok: false, reason: "forbidden" };
    return { ok: true, name };
  }

  function splitArgs(text) {
    const args = [];
    let current = [];
    let inQuotes = false;
    let quoteChar = "";
    for (const ch of String(text == null ? "" : text)) {
      if (ch === '"' || ch === "'") {
        if (inQuotes && ch === quoteChar) {
          inQuotes = false;
        } else if (!inQuotes) {
          inQuotes = true;
          quoteChar = ch;
        } else {
          current.push(ch);
        }
      } else if (/\s/.test(ch) && !inQuotes) {
        if (current.length) {
          args.push(current.join(""));
          current = [];
        }
      } else {
        current.push(ch);
      }
    }
    if (current.length) args.push(current.join(""));
    return args;
  }

  function buildArtifactUrl(sid, name) {
    return "/api/builder/artifact/" + encodeURIComponent(sid) + "/" + encodeURIComponent(name);
  }

  function formatBytes(bytes) {
    if (typeof bytes !== "number" || !isFinite(bytes) || bytes < 0) return "-";
    if (bytes < 1024) return bytes + " B";
    const units = ["KiB", "MiB", "GiB"];
    let value = bytes / 1024;
    let index = 0;
    while (value >= 1024 && index < units.length - 1) {
      value /= 1024;
      index += 1;
    }
    return value.toFixed(value < 10 ? 1 : 0) + " " + units[index];
  }

  function normalizeKind(kind) {
    return kind === "python" ? "python" : "cpp";
  }

  function classifyLogLine(line) {
    const text = String(line == null ? "" : line);
    if (/error:|fatal error|错误|exception|traceback|failed to/i.test(text)) return "error";
    if (/warning:|警告/i.test(text)) return "warn";
    return "info";
  }

  function clampInt(value, min, max, fallback) {
    const n = parseInt(value, 10);
    if (!isFinite(n)) return fallback;
    return Math.max(min, Math.min(max, n));
  }

  const pure = {
    validateFileName,
    splitArgs,
    buildArtifactUrl,
    formatBytes,
    normalizeKind,
    classifyLogLine,
    clampInt,
  };

  if (typeof document === "undefined" || typeof window === "undefined") {
    return pure;
  }

  // ---------------------------------------------------------------------
  // DOM 应用
  // ---------------------------------------------------------------------

  const $ = (id) => document.getElementById(id);

  const state = {
    lang: (document.documentElement.getAttribute("lang") || "zh-CN"),
    strings: {},
    kind: "cpp",
    files: {},
    active: null,
    sid: null,
    lastBuild: null,
    artifacts: {},
    consoleTab: "build",
    allowWeak: false,
    busy: false,
    draftTimer: null,
    busyWhich: null,
  };

  function t(key, fallback) {
    return state.strings[key] || fallback || key;
  }

  function tf(key, params, fallback) {
    let text = t(key, fallback);
    if (params) {
      Object.keys(params).forEach((name) => {
        text = text.replace(new RegExp("\\{" + name + "\\}", "g"), String(params[name]));
      });
    }
    return text;
  }

  function applyI18n() {
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      const fallback = el.textContent.trim();
      el.textContent = t(key, fallback);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      const key = el.getAttribute("data-i18n-placeholder");
      el.setAttribute("placeholder", t(key, el.getAttribute("placeholder") || ""));
    });
    document.querySelectorAll("[data-i18n-title]").forEach((el) => {
      el.setAttribute("title", t(el.getAttribute("data-i18n-title"), el.getAttribute("title") || ""));
    });
    document.querySelectorAll("[data-i18n-aria-label]").forEach((el) => {
      el.setAttribute("aria-label", t(el.getAttribute("data-i18n-aria-label"),
        el.getAttribute("aria-label") || ""));
    });
    document.title = t("builder.page_title", document.title);
  }

  async function api(path, options) {
    const opts = options || {};
    const init = { method: opts.method || "GET", credentials: "same-origin" };
    if (opts.body !== undefined) {
      init.headers = { "Content-Type": "application/json" };
      init.body = JSON.stringify(opts.body);
    }
    let response;
    try {
      response = await fetch(path, init);
    } catch (networkError) {
      const err = new Error(t("builder.action_failed", "Network error"));
      err.code = "builder_invalid_request";
      throw err;
    }
    let data = null;
    try {
      data = await response.json();
    } catch (parseError) {
      const err = new Error("HTTP " + response.status);
      err.code = "builder_invalid_request";
      err.status = response.status;
      throw err;
    }
    if (!response.ok || !data || data.ok === false) {
      const info = (data && data.error) || {};
      const err = new Error(info.message || info.code || ("HTTP " + response.status));
      err.code = info.code || "builder_invalid_request";
      err.params = info.params || {};
      err.status = response.status;
      throw err;
    }
    return data.result;
  }

  // ---- 主题 / 语言 -----------------------------------------------------

  function syncThemePressed() {
    const btn = $("bs-theme");
    if (btn) {
      btn.setAttribute("aria-pressed",
        document.documentElement.dataset.theme === "dark" ? "true" : "false");
    }
  }

  function initTheme() {
    let theme = null;
    try {
      theme = localStorage.getItem(THEME_KEY);
    } catch (e) { /* 隐私模式下忽略 */ }
    if (!theme) {
      theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark" : "light";
    }
    document.documentElement.dataset.theme = theme;
    syncThemePressed();
    $("bs-theme").addEventListener("click", () => {
      const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try { localStorage.setItem(THEME_KEY, next); } catch (e) { /* ignore */ }
      syncThemePressed();
    });
    $("bs-lang").addEventListener("click", () => {
      const match = /lang=([a-z-]+)/i.exec($("bs-lang").getAttribute("href") || "");
      if (match) {
        try { localStorage.setItem("toolbox.lang", match[1]); } catch (e) { /* ignore */ }
      }
    });
  }

  // ---- 草稿 ------------------------------------------------------------

  function readOptions() {
    if (state.kind === "python") {
      return { entry: ($("opt-entry").value || "main.py").trim() };
    }
    return {
      std: $("opt-std").value,
      debug: $("opt-debug").checked,
      static: $("opt-static").checked,
      target: ($("opt-target").value || "app").trim() || "app",
      backend: "auto",
    };
  }

  function readRunOptions() {
    return {
      args: $("run-args").value || "",
      stdin: $("run-stdin").value || "",
      timeout: clampInt($("run-timeout").value, 1, 30, 10),
    };
  }

  function saveDraft() {
    clearTimeout(state.draftTimer);
    state.draftTimer = setTimeout(() => {
      try {
        const draft = {
          version: 1,
          kind: state.kind,
          files: state.files,
          active: state.active,
          options: readOptions(),
          run: readRunOptions(),
          savedAt: Date.now(),
        };
        localStorage.setItem(DRAFT_KEY, JSON.stringify(draft));
        $("bs-draft-status").textContent = t("builder.draft_saved");
      } catch (e) { /* 配额/隐私模式：静默 */ }
    }, 350);
  }

  function loadDraft() {
    try {
      const raw = localStorage.getItem(DRAFT_KEY);
      if (!raw) return null;
      const draft = JSON.parse(raw);
      if (draft && draft.version === 1 && draft.files && typeof draft.files === "object") {
        return draft;
      }
    } catch (e) { /* 损坏草稿忽略 */ }
    return null;
  }

  function restoreDraft(draft) {
    state.kind = normalizeKind(draft.kind);
    state.files = {};
    Object.keys(draft.files).forEach((name) => {
      const validated = validateFileName(name);
      if (validated.ok && typeof draft.files[name] === "string") {
        state.files[validated.name] = draft.files[name];
      }
    });
    const names = Object.keys(state.files).sort();
    state.active = names.indexOf(draft.active) !== -1 ? draft.active : (names[0] || null);
    if (draft.options) {
      if (state.kind === "python") {
        $("opt-entry").value = draft.options.entry || "main.py";
      } else {
        if (draft.options.std) $("opt-std").value = draft.options.std;
        $("opt-debug").checked = draft.options.debug !== false;
        $("opt-static").checked = draft.options.static !== false;
        $("opt-target").value = draft.options.target || "app";
      }
    }
    if (draft.run) {
      $("run-args").value = draft.run.args || "";
      $("run-stdin").value = draft.run.stdin || "";
      $("run-timeout").value = draft.run.timeout || 10;
    }
    syncKindUI();
    renderAll();
  }

  // ---- 文件与编辑器 ----------------------------------------------------

  function commitEditor() {
    if (state.active && Object.prototype.hasOwnProperty.call(state.files, state.active)) {
      state.files[state.active] = $("bs-editor").value;
    }
  }

  function selectFile(name) {
    commitEditor();
    state.active = name;
    showEditorView();
    renderFileList();
    renderEditorTabs();
    $("bs-editor").value = state.files[name] || "";
    updateCursor();
    saveDraft();
  }

  function showEditorView() {
    $("bs-editor").hidden = false;
    $("bs-makefile-view").hidden = true;
    $("bs-makefile-tab").classList.remove("is-active");
  }

  function showMakefileView() {
    $("bs-editor").hidden = true;
    $("bs-makefile-view").hidden = false;
    $("bs-makefile-tab").classList.add("is-active");
  }

  function renderFileList() {
    const ul = $("bs-file-list");
    ul.textContent = "";
    const names = Object.keys(state.files).sort();
    $("bs-empty-files").hidden = names.length > 0;
    names.forEach((name) => {
      const li = document.createElement("li");
      li.className = "bs-file-row" + (name === state.active ? " is-active" : "");
      const label = document.createElement("span");
      label.className = "bs-file-name";
      label.textContent = name;
      const del = document.createElement("button");
      del.type = "button";
      del.className = "bs-file-del";
      del.textContent = "×";
      del.title = t("builder.delete");
      del.setAttribute("aria-label", t("builder.delete") + " " + name);
      del.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteFile(name);
      });
      li.append(label, del);
      li.addEventListener("click", () => selectFile(name));
      ul.appendChild(li);
    });
  }

  function renderEditorTabs() {
    const bar = $("bs-editor-tabs");
    bar.textContent = "";
    Object.keys(state.files).sort().forEach((name) => {
      const tab = document.createElement("button");
      tab.type = "button";
      tab.className = "bs-editor-tab" + (name === state.active ? " is-active" : "");
      const label = document.createElement("span");
      label.textContent = name;
      const close = document.createElement("span");
      close.className = "bs-tab-x";
      close.textContent = "×";
      close.setAttribute("role", "button");
      close.setAttribute("aria-label", t("builder.delete") + " " + name);
      close.addEventListener("click", (event) => {
        event.stopPropagation();
        deleteFile(name);
      });
      tab.append(label, close);
      tab.addEventListener("click", () => selectFile(name));
      bar.appendChild(tab);
    });
  }

  function renderAll() {
    renderFileList();
    renderEditorTabs();
    if (state.active && Object.prototype.hasOwnProperty.call(state.files, state.active)) {
      $("bs-editor").value = state.files[state.active];
    } else {
      $("bs-editor").value = "";
    }
    updateCursor();
    updateBuildAvailability();
  }

  function addFile() {
    const raw = $("bs-new-name").value;
    const result = validateFileName(raw);
    if (!result.ok) {
      setAction(result.reason === "empty"
        ? t("builder.file_name_empty")
        : t("builder.file_name_invalid"), "error");
      return;
    }
    const name = result.name;
    if (Object.prototype.hasOwnProperty.call(state.files, name)) {
      setAction(t("builder.file_exists"), "error");
      return;
    }
    state.files[name] = "";
    state.active = name;
    $("bs-new-name").value = "";
    showEditorView();
    renderAll();
    saveDraft();
    $("bs-editor").focus();
  }

  function deleteFile(name) {
    commitEditor();
    if (!window.confirm(tf("builder.confirm_delete", { name }))) return;
    delete state.files[name];
    if (state.active === name) {
      const names = Object.keys(state.files).sort();
      state.active = names[0] || null;
    }
    renderAll();
    saveDraft();
  }

  function clearFiles() {
    if (!Object.keys(state.files).length) return;
    if (!window.confirm(t("builder.confirm_clear"))) return;
    state.files = {};
    state.active = null;
    state.sid = null;
    state.lastBuild = null;
    state.artifacts = {};
    resetDownloads();
    $("bs-makefile-tab").hidden = true;
    $("bs-makefile-view").textContent = "";
    resetRunOutputs();
    renderAll();
    saveDraft();
  }

  function focusEditor() {
    const editor = $("bs-editor");
    editor.focus();
    const len = editor.value.length;
    editor.setSelectionRange(len, len);
  }

  function updateCursor() {
    const editor = $("bs-editor");
    const pos = editor.selectionStart || 0;
    const before = editor.value.slice(0, pos);
    const line = before.split("\n").length;
    const col = pos - before.lastIndexOf("\n");
    $("bs-cursor").textContent = "Ln " + line + ", Col " + col;
  }

  // ---- 类型切换 / 示例 -------------------------------------------------

  function syncKindUI() {
    document.querySelectorAll(".bs-kind-tabs .bs-tab").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.kind === state.kind);
    });
    $("bs-cpp-options").hidden = state.kind !== "cpp";
    $("bs-py-options").hidden = state.kind !== "python";
    updateBuildAvailability();
  }

  async function loadSample(kind) {
    const result = await api("/api/builder/sample?kind=" + encodeURIComponent(kind));
    state.kind = normalizeKind(result.kind);
    state.files = {};
    Object.keys(result.files || {}).forEach((name) => {
      state.files[name] = result.files[name];
    });
    const names = Object.keys(state.files).sort();
    state.active = state.kind === "python"
      ? (names.indexOf("main.py") !== -1 ? "main.py" : names[0])
      : (names.indexOf("main.cpp") !== -1 ? "main.cpp" : names[0]);
    state.sid = null;
    state.lastBuild = null;
    state.artifacts = {};
    resetDownloads();
    $("bs-makefile-tab").hidden = true;
    $("bs-makefile-view").textContent = "";
    resetRunOutputs();
    syncKindUI();
    renderAll();
    saveDraft();
  }

  async function switchKind(kind) {
    kind = normalizeKind(kind);
    if (kind === state.kind) return;
    commitEditor();
    const hasContent = Object.keys(state.files).some(
      (name) => (state.files[name] || "").trim().length > 0);
    if (hasContent) {
      const label = kind === "python" ? t("builder.kind_python") : t("builder.kind_cpp");
      if (!window.confirm(tf("builder.confirm_switch", { kind: label }))) return;
    }
    await loadSample(kind);
  }

  // ---- 状态 pill -------------------------------------------------------

  function shortVersion(version) {
    const match = /\d+\.\d+\.\d+/.exec(version || "");
    return match ? match[0] : (version || "");
  }

  function renderStatus(status) {
    const toolchain = status.toolchain || {};
    const sandbox = status.sandbox || {};
    const tcPill = $("pill-toolchain");
    if (toolchain.cxx) {
      tcPill.dataset.state = "ok";
      $("pill-toolchain-value").textContent =
        (toolchain.cxx_kind || "g++") + " " + shortVersion(toolchain.cxx_version);
    } else if (state.kind === "python") {
      tcPill.dataset.state = "ok";
      $("pill-toolchain-value").textContent = "python " + shortVersion(toolchain.python_version);
    } else {
      tcPill.dataset.state = "error";
      $("pill-toolchain-value").textContent = t("builder.status_missing");
    }
    tcPill.title = [toolchain.cxx, toolchain.cc, toolchain.make, toolchain.python]
      .filter(Boolean).join("\n");

    const sbPill = $("pill-sandbox");
    if (sandbox.enforced) {
      sbPill.dataset.state = "ok";
      $("pill-sandbox-value").textContent = t("builder.sandbox_enforced");
    } else {
      sbPill.dataset.state = "warn";
      $("pill-sandbox-value").textContent = t("builder.sandbox_weak");
      showWeakBanner(true);
    }
    sbPill.title = [
      sandbox.kind,
      sandbox.detail,
      sandbox.network_blocked ? t("builder.network_blocked") : "",
      sandbox.filesystem_isolated ? t("builder.fs_isolated") : "",
    ].filter(Boolean).join("\n");

    updateBuildAvailability(toolchain);
  }

  function renderStatusError(error) {
    $("pill-toolchain").dataset.state = "error";
    $("pill-toolchain-value").textContent = t("builder.status_missing");
    $("pill-sandbox").dataset.state = "warn";
    $("pill-sandbox-value").textContent = t("builder.sandbox_weak");
    setAction(error.message || t("builder.action_failed"), "error");
  }

  function showWeakBanner(show) {
    $("bs-weak-banner").hidden = !show;
    if (show) {
      state.allowWeak = $("bs-allow-weak").checked;
    }
  }

  function updateBuildAvailability(toolchain) {
    const tc = toolchain || (state._status && state._status.toolchain) || null;
    const buildBtn = $("btn-build");
    const runBtn = $("btn-run");
    if (state.busy) return;
    const hasFiles = Object.keys(state.files || {}).length > 0;
    const cppMissing = state.kind === "cpp" && tc && !tc.cxx;
    buildBtn.disabled = !hasFiles || cppMissing;
    buildBtn.title = cppMissing ? t("builder.no_compiler_hint") : "";
    // 无文件时构建/运行均无意义；有文件但尚未构建时运行仍可点击，由 onRun
    // 给出“请先构建”的引导（state.sid 为空）。
    runBtn.disabled = !hasFiles;
  }

  // ---- 控制台 ----------------------------------------------------------

  function switchConsole(tab) {
    state.consoleTab = tab;
    document.querySelectorAll(".bs-console-tabs-bar .bs-tab[data-console]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.console === tab);
    });
    $("console-build").hidden = tab !== "build";
    $("console-run").hidden = tab !== "run";
  }

  function renderConsole(pre, text) {
    pre.textContent = "";
    const lines = String(text == null ? "" : text).split(/\r?\n/);
    const fragment = document.createDocumentFragment();
    let start = 0;
    if (lines.length > MAX_LOG_LINES) {
      start = lines.length - MAX_LOG_LINES;
      const note = document.createElement("div");
      note.className = "bs-log-line bs-log-warn";
      note.textContent = "…";
      fragment.appendChild(note);
    }
    for (let i = start; i < lines.length; i += 1) {
      const line = lines[i];
      const div = document.createElement("div");
      div.className = "bs-log-line bs-log-" + classifyLogLine(line);
      div.textContent = line;
      fragment.appendChild(div);
    }
    pre.appendChild(fragment);
    pre.scrollTop = pre.scrollHeight;
  }

  function setAction(message, kind) {
    const el = $("bs-action-status");
    el.textContent = message || "";
    el.className = "bs-action-status" + (kind ? " is-" + kind : "");
  }

  // 切换到另一个项目/示例或清空时，旧项目的构建/运行日志与状态不再适用，
  // 一并清空，避免把上一项目的成功/失败结果误读为当前项目。
  function resetRunOutputs() {
    renderConsole($("console-build"), "");
    renderConsole($("console-run"), "");
    setAction("");
  }

  function setBusy(busy, which) {
    state.busy = busy;
    state.busyWhich = busy ? which : null;
    const buildBtn = $("btn-build");
    const runBtn = $("btn-run");
    buildBtn.disabled = busy;
    runBtn.disabled = busy;
    if (busy) {
      if (which === "build") buildBtn.textContent = t("builder.building");
      if (which === "run") runBtn.textContent = t("builder.running");
    } else {
      buildBtn.textContent = t("builder.build");
      runBtn.textContent = t("builder.run");
      updateBuildAvailability();
    }
  }

  // ---- 下载 ------------------------------------------------------------

  function resetDownloads() {
    ["dl-exe", "dl-zip", "dl-makefile"].forEach((id) => {
      const btn = $(id);
      btn.disabled = true;
      btn.dataset.url = "";
    });
  }

  function setDownload(id, url) {
    const btn = $(id);
    if (!url) {
      btn.disabled = true;
      btn.dataset.url = "";
      return;
    }
    btn.disabled = false;
    btn.dataset.url = url;
  }

  function updateDownloads(result) {
    const byName = {};
    (result.artifacts || []).forEach((artifact) => {
      byName[artifact.name] = artifact.url;
    });
    state.artifacts = byName;
    setDownload("dl-zip", byName["sources.zip"] || "");
    setDownload("dl-makefile", byName["Makefile"] || "");
    const exeName = result.target && /\.exe$/i.test(result.target)
      ? result.target
      : Object.keys(byName).find((name) => /\.exe$/i.test(name));
    setDownload("dl-exe", exeName ? byName[exeName] : "");
  }

  function triggerDownload(url, filename) {
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename || "";
    anchor.rel = "noopener";
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
  }

  // ---- 构建 / 运行 -----------------------------------------------------

  async function onBuild() {
    commitEditor();
    const names = Object.keys(state.files);
    if (!names.length) {
      setAction(t("builder.empty_files"), "error");
      return;
    }
    for (const name of names) {
      const validated = validateFileName(name);
      if (!validated.ok) {
        setAction(t("builder.file_name_invalid"), "error");
        return;
      }
    }
    const options = readOptions();
    if (state.kind === "python" && !/\.py$/i.test(options.entry)) {
      setAction(t("builder.file_name_invalid"), "error");
      return;
    }
    setBusy(true, "build");
    switchConsole("build");
    renderConsole($("console-build"), t("builder.building") + " …");
    try {
      const result = await api("/api/builder/build", {
        method: "POST",
        body: {
          kind: state.kind,
          files: state.files,
          options,
          allow_weak: state.allowWeak,
        },
      });
      state.sid = result.sid;
      state.lastBuild = result;
      let log = result.log || "";
      if (result.timed_out) {
        log += "\n" + t("builder.timed_out");
      }
      renderConsole($("console-build"), log);
      if (result.makefile) {
        $("bs-makefile-view").textContent = result.makefile;
        $("bs-makefile-tab").hidden = false;
      }
      updateDownloads(result);
      setAction(result.ok ? t("builder.build_ok") : t("builder.build_failed"),
        result.ok ? "ok" : "error");
      saveDraft();
    } catch (error) {
      handleActionError(error, "build");
    } finally {
      setBusy(false);
    }
  }

  async function onRun() {
    if (!state.sid) {
      setAction(t("builder.no_sid"), "error");
      switchConsole("build");
      return;
    }
    const runOptions = readRunOptions();
    setBusy(true, "run");
    switchConsole("run");
    renderConsole($("console-run"), t("builder.running") + " …");
    try {
      const result = await api("/api/builder/run", {
        method: "POST",
        body: {
          sid: state.sid,
          args: runOptions.args,
          stdin: runOptions.stdin,
          timeout: runOptions.timeout,
          allow_weak: state.allowWeak,
        },
      });
      let log = result.log || "";
      if (result.timed_out) log += "\n" + t("builder.timed_out");
      renderConsole($("console-run"), log);
      const status = result.timed_out
        ? t("builder.timed_out")
        : tf("builder.run_exit", { code: result.exit_code == null ? "-" : result.exit_code });
      setAction(status, result.ok ? "ok" : "error");
    } catch (error) {
      handleActionError(error, "run");
    } finally {
      setBusy(false);
    }
  }

  function handleActionError(error, which) {
    const pre = which === "run" ? $("console-run") : $("console-build");
    if (error.code === "builder_sandbox_confirmation_required") {
      showWeakBanner(true);
      $("bs-allow-weak").focus();
    }
    if (error.code === "builder_session_not_found" || error.code === "builder_artifact_not_found") {
      state.sid = null;
    }
    renderConsole(pre, error.message || String(error));
    setAction(error.message || t("builder.action_failed"), "error");
  }

  async function copyLog() {
    const pre = state.consoleTab === "build" ? $("console-build") : $("console-run");
    const text = pre.textContent || "";
    try {
      await navigator.clipboard.writeText(text);
      setAction(t("builder.copied"), "ok");
    } catch (e) {
      const area = document.createElement("textarea");
      area.value = text;
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand("copy");
        setAction(t("builder.copied"), "ok");
      } catch (err) {
        setAction(t("builder.copy_failed"), "error");
      }
      area.remove();
    }
  }

  // ---- 事件绑定与启动 --------------------------------------------------

  function bindEvents() {
    $("bs-add-file").addEventListener("click", addFile);
    $("bs-new-name").addEventListener("keydown", (event) => {
      if (event.key === "Enter") addFile();
    });
    $("bs-sample").addEventListener("click", () => loadSample(state.kind));
    $("bs-clear").addEventListener("click", clearFiles);
    document.querySelectorAll(".bs-kind-tabs .bs-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchKind(btn.dataset.kind));
    });

    const editor = $("bs-editor");
    editor.addEventListener("input", () => {
      commitEditor();
      updateCursor();
      saveDraft();
    });
    editor.addEventListener("keyup", updateCursor);
    editor.addEventListener("click", updateCursor);
    editor.addEventListener("keydown", (event) => {
      if (event.key === "Tab") {
        event.preventDefault();
        const start = editor.selectionStart;
        const end = editor.selectionEnd;
        editor.value = editor.value.slice(0, start) + "    " + editor.value.slice(end);
        editor.selectionStart = editor.selectionEnd = start + 4;
        commitEditor();
        saveDraft();
      }
    });

    $("bs-makefile-tab").addEventListener("click", showMakefileView);
    $("btn-build").addEventListener("click", onBuild);
    $("btn-run").addEventListener("click", onRun);
    $("btn-copy-log").addEventListener("click", copyLog);
    document.querySelectorAll(".bs-console-tabs-bar .bs-tab[data-console]").forEach((btn) => {
      btn.addEventListener("click", () => switchConsole(btn.dataset.console));
    });

    $("bs-allow-weak").addEventListener("change", (event) => {
      state.allowWeak = event.target.checked;
    });

    ["opt-std", "opt-debug", "opt-static", "opt-target", "opt-entry",
      "run-args", "run-stdin", "run-timeout"].forEach((id) => {
      $(id).addEventListener("change", saveDraft);
      $(id).addEventListener("input", saveDraft);
    });

    [["dl-exe", "app.exe"], ["dl-zip", "sources.zip"], ["dl-makefile", "Makefile"]].forEach(
      ([id, fallbackName]) => {
        $(id).addEventListener("click", () => {
          const url = $(id).dataset.url;
          if (url) triggerDownload(url, fallbackName);
        });
      });
  }

  async function init() {
    initTheme();
    bindEvents();
    applyI18n();
    try {
      state.strings = await api(
        "/api/builder/strings?lang=" + encodeURIComponent(state.lang));
    } catch (e) {
      state.strings = {};
    }
    applyI18n();

    const draft = loadDraft();
    if (draft) {
      restoreDraft(draft);
    } else {
      try {
        await loadSample("cpp");
      } catch (e) {
        setAction(e.message || t("builder.action_failed"), "error");
      }
    }

    try {
      const status = await api("/api/builder/toolchain");
      state._status = status;
      renderStatus(status);
    } catch (e) {
      renderStatusError(e);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  return pure;
});
