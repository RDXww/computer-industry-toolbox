"use strict";

const form = document.querySelector("#tool-form");
const panels = Array.from(document.querySelectorAll("fieldset"));
const search = document.querySelector("#search");
const noMatches = document.querySelector("#no-matches");
const overview = document.querySelector("#overview");
const heading = document.querySelector("#tool-heading");
const home = document.querySelector("#home");
const sidebar = document.querySelector("#sidebar");
const menu = document.querySelector("#menu");
const drawer = document.querySelector("#drawer");
const narrow = matchMedia("(max-width: 52rem)");
const theme = document.querySelector("#theme");
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const language = document.querySelector("#language");
const languageKey = "toolbox.lang";
const run = document.querySelector("button[type=submit]");
const output = document.querySelector("#output");
const result = document.querySelector("#result");
const elapsed = document.querySelector("#elapsed");
const copyButton = document.querySelector("#copy-result");
const downloadButton = document.querySelector("#download-result");
const copyStatus = document.querySelector("#copy-status");

// ---- 专业视角投影层（只重渲染导航/快捷入口，不触碰表单与结果） ----
const PROFILE_GENERAL = "general";
const profileSwitch = document.querySelector("#profile-switch");
const navGroups = document.querySelector("#nav-groups");
const hiddenResults = document.querySelector("#hidden-results");
const profileNotice = document.querySelector("#profile-notice");
const profileNoticeText = document.querySelector("#profile-notice-text");
const profileNoticeGeneral = document.querySelector("#profile-notice-general");
const profileStatus = document.querySelector("#profile-status");
const shortcutsBox = document.querySelector(".shortcuts");
let catalogCache = null;
let currentProfile = profileSwitch ? profileSwitch.value || PROFILE_GENERAL : PROFILE_GENERAL;
let profileController = null;
let active;
let pending;

// ---- 非敏感表单草稿：会话级存储，secret/疑似敏感键由 draft-store 强制过滤 ----
const draftStore = typeof window !== "undefined" ? window.ToolboxDrafts || null : null;
const draftBackend = draftStore ? draftStore.createBrowserStore() : null;
const draftDebouncer = draftStore
  ? draftStore.debounce(() => flushActiveDraft(), draftStore.DEFAULT_DEBOUNCE_MS)
  : null;

function panelControls(panel) {
  if (!panel || typeof panel.querySelectorAll !== "function") return [];
  return Array.from(panel.querySelectorAll("input, textarea, select"));
}

function schemaForPanel(panel) {
  const toolId = panel?.dataset?.tool;
  const meta = catalogCache?.all?.find(item => item.id === toolId);
  if (meta && Array.isArray(meta.params)) {
    return meta.params.map(param => ({
      key: param.key,
      type: param.type,
      choices: Array.isArray(param.choices) ? param.choices : undefined,
      secret: param.type === "secret" || param.secret === true,
    }));
  }
  return draftStore ? draftStore.schemaFromControls(panelControls(panel)) : [];
}

function collectPanelDraft(panel) {
  if (!draftStore || !panel) return {};
  const controls = panelControls(panel);
  return draftStore.collectValues(controls, schemaForPanel(panel));
}

function savePanelDraft(panel) {
  if (!draftStore || !draftBackend || !panel?.dataset?.tool) return null;
  const schema = schemaForPanel(panel);
  const values = draftStore.collectValues(panelControls(panel), schema);
  return draftBackend.saveTool(panel.dataset.tool, values, schema);
}

let lastDraftTool = "";
let lastDraftSignature = "";

function draftSchemaSignature(toolId, schema) {
  const canonicalType = type => ({
    string: "text",
    textarea: "text",
    integer: "int",
    number: "number",
    select: "enum",
    radio: "enum",
    checkbox: "bool",
  }[type] || type);
  const normalized = schema.map(field => [
    field.key,
    canonicalType(field.type),
    Array.isArray(field.choices) ? [...field.choices] : [],
    field.secret === true ? 1 : 0,
  ]);
  return `${toolId}:${JSON.stringify(normalized)}`;
}

function restorePanelDraft(panel, options = {}) {
  if (!draftStore || !draftBackend || !panel?.dataset?.tool) return {};
  const toolId = panel.dataset.tool;
  const controls = panelControls(panel);
  const schema = schemaForPanel(panel);
  const signature = draftSchemaSignature(toolId, schema);
  if (!options.force && lastDraftTool === toolId && lastDraftSignature === signature) {
    return {};
  }
  lastDraftTool = toolId;
  lastDraftSignature = signature;
  const loaded = draftBackend.loadTool(toolId, schema);
  draftStore.applyValues(controls, loaded.values, schema);
  // 双保险：草稿模块从不读取/写入密码值；恢复后仍显式清空并复位显隐状态。
  clearSecretInputs(panel);
  if (loaded.changed) draftBackend.pruneTool(toolId, schema);
  return loaded.values;
}

function flushActiveDraft() {
  if (!active) return null;
  return savePanelDraft(active);
}

function scheduleDraftSave() {
  if (!active || !draftDebouncer) return;
  draftDebouncer();
}

if (form) {
  form.addEventListener("input", scheduleDraftSave);
  form.addEventListener("change", scheduleDraftSave);
}
if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("pagehide", flushActiveDraft);
}
if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flushActiveDraft();
  });
}
if (typeof window !== "undefined") {
  window.ToolboxDraftsApp = {
    schemaForPanel,
    collectPanelDraft,
    savePanelDraft,
    restorePanelDraft,
    flushActiveDraft,
    scheduleDraftSave,
  };
}

function preference(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function remember(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {}
}

function restoreLanguage() {
  if (new URLSearchParams(location.search).has("lang")) return;
  if (preference(languageKey) === language.lang) location.replace(language.href);
}

language.addEventListener("click", () => remember(languageKey, language.lang));

let savedTheme = preference("toolbox.theme");
function applyTheme() {
  const dark = savedTheme === "dark" || (savedTheme !== "light" && systemDark.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  theme.setAttribute("aria-pressed", String(dark));
}

theme.addEventListener("click", () => {
  savedTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme();
  remember("toolbox.theme", savedTheme);
});
systemDark.addEventListener("change", applyTheme);
applyTheme();

function openMenu() {
  if (!narrow.matches || drawer.open) return;
  drawer.append(sidebar);
  drawer.showModal();
  menu.setAttribute("aria-expanded", "true");
}

menu.addEventListener("click", openMenu);
document.querySelector("#close-menu").addEventListener("click", () => drawer.close());
drawer.addEventListener("click", event => {
  if (event.target === drawer || event.target.closest("a")) drawer.close();
});
drawer.addEventListener("close", () => {
  document.querySelector(".workspace").prepend(sidebar);
  menu.setAttribute("aria-expanded", "false");
});
narrow.addEventListener("change", () => {
  if (drawer.open) drawer.close();
});
document.addEventListener("keydown", event => {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || event.isComposing) return;
  if (event.target.matches("input, textarea, select")) return;
  event.preventDefault();
  openMenu();
  search.focus();
});

function filterTools() {
  const query = search.value.trim().toLowerCase();
  // 切换视角会重建 details 节点，必须每次实时查询，不能缓存静态 NodeList。
  const groupNodes = document.querySelectorAll("nav details");
  let matches = 0;
  for (const group of groupNodes) {
    let count = 0;
    for (const link of group.querySelectorAll("a")) {
      link.hidden = !link.dataset.search.toLowerCase().includes(query);
      if (!link.hidden) count++;
    }
    matches += count;
    group.hidden = count === 0;
    group.querySelector("summary .group-count").textContent = count;
    if (query) {
      group.dataset.wasOpen ??= String(group.open);
      // 零匹配分组显式折叠（含原本展开的分组）；清空搜索时由下方 wasOpen 逻辑恢复。
      group.open = count > 0;
    } else if (group.dataset.wasOpen !== undefined) {
      group.open = group.dataset.wasOpen === "true";
      delete group.dataset.wasOpen;
    }
  }
  // hidden 工具不在任何 details 内，由独立容器展示并打“不在当前视角”徽标。
  const hiddenMatches = renderHiddenResults(query);
  noMatches.hidden = !query || matches + hiddenMatches > 0;
}

function resetResult(text = "") {
  elapsed.textContent = "";
  copyStatus.textContent = "";
  copyButton.disabled = true;
  downloadButton.disabled = true;
  result.classList.remove("error");
  result.textContent = text;
}

function showResponse(data, started) {
  const duration = (performance.now() - started).toFixed(1);
  elapsed.textContent = elapsed.dataset.label.replace("{ms}", duration);
  result.classList.toggle("error", !data.ok);
  const payload = data.ok ? data.result : data.error;
  result.textContent = window.ToolboxJSON.stringifyLossless(payload, 2);
  copyButton.disabled = !data.ok;
  downloadButton.disabled = !data.ok;
}

// ---- secret 字段（type="secret"）：显隐切换 + 仅成功后清空 ----
// 纯函数：把 root 内所有密码框清空，并把显隐按钮复位为“隐藏态”。
// 不触碰 localStorage/sessionStorage，不写 URL，也不把值写入 DOM 文本。
function resetSecretToggle(button) {
  const field = button.closest ? button.closest(".secret-field") : button.parentElement;
  const input = field ? field.querySelector("input[type=password], input[type=text]") : null;
  if (input) input.type = "password";
  button.setAttribute("aria-pressed", "false");
  const label = button.dataset.showLabel || "";
  button.textContent = label;
  button.setAttribute("aria-label", label);
}

function clearSecretInputs(root) {
  const scope = root || document;
  for (const input of scope.querySelectorAll("input[type=password]")) {
    input.value = "";
  }
  for (const button of scope.querySelectorAll("button[data-toggle-secret]")) {
    resetSecretToggle(button);
  }
}

// 仅在业务响应 ok:true 后清空；失败（含网络错误）保留输入以便修正。
// 返回是否执行了清空，便于 node 测试断言分支。
function clearSecretsAfterResponse(data, root) {
  if (data && data.ok === true) {
    clearSecretInputs(root);
    return true;
  }
  return false;
}

document.addEventListener("click", event => {
  const target = event.target;
  const button = target && target.closest ? target.closest("button[data-toggle-secret]") : null;
  if (!button) return;
  event.preventDefault();
  const field = button.closest(".secret-field") || button.parentElement;
  const input = field && field.querySelector("input");
  if (!input) return;
  const willShow = input.type === "password";
  input.type = willShow ? "text" : "password";
  button.setAttribute("aria-pressed", String(willShow));
  const label = willShow ? button.dataset.hideLabel : button.dataset.showLabel;
  button.textContent = label;
  button.setAttribute("aria-label", label);
});

// 供 tests/js/secret_clear.test.mjs 在 vm + DOM 桩中直接测试纯逻辑。
if (typeof window !== "undefined") {
  window.ToolboxSecrets = {clearSecretInputs, clearSecretsAfterResponse, resetSecretToggle};
}

copyButton.addEventListener("click", async () => {
  const request = pending;
  try {
    await navigator.clipboard.writeText(result.textContent);
    if (pending === request) copyStatus.textContent = copyStatus.dataset.copied;
  } catch {
    if (pending !== request) return;
    window.getSelection()?.selectAllChildren(result);
    copyStatus.textContent = copyStatus.dataset.failed;
  }
});

downloadButton.addEventListener("click", () => {
  const request = pending;
  try {
    const blob = new Blob([result.textContent], {type: "application/json;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    const toolId = active?.dataset.tool ?? "result";
    anchor.href = url;
    anchor.download = `toolbox-${toolId}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
    if (pending === request) copyStatus.textContent = copyStatus.dataset.downloaded;
  } catch {
    if (pending !== request) return;
    copyStatus.textContent = copyStatus.dataset.downloadFailed;
  }
});

function syncActiveNav(tool) {
  language.hash = active?.dataset.tool ?? "";
  // 仅同步分组内链接；#hidden-results 的链接不属于任何 details。
  const groupLinks = document.querySelectorAll("#nav-groups a");
  let matched = false;
  for (const link of groupLinks) {
    if (link.hash === language.hash) {
      link.setAttribute("aria-current", "page");
      const group = link.closest("details");
      if (group) group.open = true;
      const iconKey = group?.dataset.group || active?.dataset.group || "misc";
      heading.querySelector(".tile").dataset.group = iconKey;
      heading.querySelector("use").setAttribute("href", `#icon-${iconKey}`);
      heading.querySelector("h2").textContent = link.textContent;
      heading.querySelector("code").textContent = tool;
      link.scrollIntoView({block: "nearest"});
      matched = true;
    } else {
      link.removeAttribute("aria-current");
    }
  }
  // hidden 工具没有分组链接：用 catalog.all 的元数据补全工具标题与图标。
  if (!matched && tool && catalogCache) {
    const meta = catalogCache.all.find(item => item.id === tool);
    if (meta) {
      heading.querySelector(".tile").dataset.group = meta.group;
      heading.querySelector("use").setAttribute("href", `#icon-${meta.group}`);
      heading.querySelector("h2").textContent = meta.name;
      heading.querySelector("code").textContent = tool;
    }
  }
  return matched;
}

function selectTool() {
  const tool = location.hash.slice(1);
  const next = panels.find(panel => panel.dataset.tool === tool);
  if (next !== active) {
    // 切换前先落盘当前工具；随后 form.reset() 会清空 DOM，目标工具再按草稿恢复。
    flushActiveDraft();
    pending?.abort();
    pending = null;
    form.reset();
    clearSecretInputs(form);
    active = next;
    overview.hidden = Boolean(active);
    heading.hidden = form.hidden = output.hidden = !active;
    if (active) home.removeAttribute("aria-current");
    else home.setAttribute("aria-current", "page");
    for (const panel of panels) {
      panel.hidden = panel.disabled = panel !== active;
    }
    resetResult();
    run.disabled = !active;
    restorePanelDraft(active, {force: true});
    window.scrollTo(0, 0);
  }
  // 视角切换重建导航后，即使选中工具未变也要重新同步 aria-current/图标/提示。
  syncActiveNav(tool);
  updateProfileNotice(tool);
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  if (!active || run.disabled) return;
  const args = Object.create(null);
  for (const field of active.elements) {
    // 显隐切换按钮等无 name 的控件不参与请求；密码框的值在此时已捕获进 args。
    if (!field.name || field.type === "button" || field.type === "submit") continue;
    if (field.type === "number" && field.value === "" && !field.validity.badInput) continue;
    args[field.name] = field.type === "checkbox" ? field.checked : field.value;
    // 注意：此处不再立即清空密码框；仅在响应 ok:true 后由 clearSecretsAfterResponse 清空，
    // 失败或网络错误时保留输入以便修正。
  }
  const request = new AbortController();
  pending = request;
  run.disabled = true;
  resetResult(result.dataset.running);
  const started = performance.now();
  try {
    const response = await fetch(`/api/run?lang=${document.documentElement.lang}`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({tool: active.dataset.tool, args}),
      signal: request.signal
    });
    // 手写无损解析：超出安全整数范围的 i64/大整数保留为 BigInt，避免精度丢失。
    const data = window.ToolboxJSON.parseLossless(await response.text());
    if (!request.signal.aborted) {
      showResponse(data, started);
      // 成功后清空当前工具面板内全部密码框并复位显隐按钮；失败保留。
      clearSecretsAfterResponse(data, active);
    }
  } catch {
    if (!request.signal.aborted) {
      showResponse({ok: false, error: {code: "request_failed", message: result.dataset.failed}}, started);
    }
  } finally {
    if (!request.signal.aborted) run.disabled = false;
  }
});

// ---- 专业视角：纯函数（node vm 测试直接驱动） ----

function resolveInitialProfile({urlProfile, storedProfile, available} = {}) {
  const ids = Array.isArray(available) ? available : [];
  if (urlProfile && ids.includes(urlProfile)) return urlProfile;
  if (storedProfile && ids.includes(storedProfile)) return storedProfile;
  if (ids.includes(PROFILE_GENERAL)) return PROFILE_GENERAL;
  return ids[0] || PROFILE_GENERAL;
}

function hiddenIdsOf(catalog) {
  return new Set((catalog && Array.isArray(catalog.hidden) ? catalog.hidden : []).map(tool => tool.id));
}

function filterHiddenTools(all, query, hiddenIds) {
  const q = String(query || "").trim().toLowerCase();
  if (!q || !Array.isArray(all)) return [];
  const ids = hiddenIds instanceof Set ? hiddenIds : new Set(hiddenIds || []);
  return all.filter(tool =>
    ids.has(tool.id)
    && `${tool.id} ${tool.name_zh || ""} ${tool.name_en || ""}`.toLowerCase().includes(q)
  );
}

function withProfileParam(href, profileId, hash, origin) {
  const url = new URL(href, origin || "http://127.0.0.1/");
  if (!profileId || profileId === PROFILE_GENERAL) url.searchParams.delete("profile");
  else url.searchParams.set("profile", profileId);
  if (hash !== undefined && hash !== null) url.hash = hash;
  return url.pathname + url.search + url.hash;
}

function languageHrefForProfile(baseHref, profileId, hash, origin) {
  return withProfileParam(baseHref, profileId, hash, origin);
}

function profileUrlFor(currentHref, profileId, hash) {
  return withProfileParam(currentHref, profileId, hash);
}

// ---- 专业视角：DOM 构建（仅 createElement/textContent，不新增 innerHTML sink） ----

const SVG_NS = "http://www.w3.org/2000/svg";

function makeIcon(iconName) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(SVG_NS, "use");
  use.setAttribute("href", `#icon-${iconName || "misc"}`);
  svg.append(use);
  return svg;
}

function buildGroupDetails(group, profileId) {
  const details = document.createElement("details");
  details.dataset.group = group.icon || "misc";
  details.dataset.profileGroup = group.id;
  // general 保持经典首屏全折叠；专业视角主组 collapsed:false 默认展开，进阶组折叠。
  details.open = profileId !== PROFILE_GENERAL && !group.collapsed;
  const summary = document.createElement("summary");
  summary.className = group.badge ? "group-summary has-badge" : "group-summary";
  const title = document.createElement("span");
  title.className = "summary-title";
  title.append(makeIcon(group.icon));
  const h2 = document.createElement("h2");
  h2.textContent = group.name;
  title.append(h2);
  const meta = document.createElement("span");
  meta.className = "summary-meta";
  if (group.badge) {
    const badge = document.createElement("span");
    badge.className = "group-badge";
    badge.textContent = group.badge;
    meta.append(badge);
  }
  const count = document.createElement("span");
  count.className = "group-count";
  count.textContent = String(group.tools.length);
  meta.append(count, makeIcon("chevron"));
  summary.append(title, meta);
  details.append(summary);
  for (const tool of group.tools) {
    const link = document.createElement("a");
    link.dataset.search = `${tool.id} ${tool.name_zh} ${tool.name_en}`;
    link.href = `#${tool.id}`;
    link.textContent = tool.name;
    details.append(link);
  }
  return details;
}

function buildShortcut(tool) {
  const anchor = document.createElement("a");
  anchor.className = "shortcut";
  anchor.href = `#${tool.id}`;
  const tile = document.createElement("span");
  tile.className = "tile";
  tile.dataset.group = tool.group;
  tile.append(makeIcon(tool.group));
  const strong = document.createElement("strong");
  strong.textContent = tool.name;
  const code = document.createElement("code");
  code.textContent = tool.id;
  anchor.append(tile, strong, code, makeIcon("arrow"));
  return anchor;
}

function buildHiddenLink(tool, badgeText) {
  const anchor = document.createElement("a");
  anchor.href = `#${tool.id}`;
  const name = document.createElement("span");
  name.className = "hidden-tool-name";
  name.textContent = tool.name;
  const badge = document.createElement("span");
  badge.className = "hidden-tool-badge";
  badge.textContent = badgeText;
  anchor.append(name, badge);
  return anchor;
}

function renderHiddenResults(query) {
  if (!hiddenResults || !catalogCache || typeof hiddenResults.replaceChildren !== "function") return 0;
  const hiddenIds = hiddenIdsOf(catalogCache);
  const matches = filterHiddenTools(catalogCache.all, query, hiddenIds);
  hiddenResults.replaceChildren();
  if (!query || !matches.length) {
    hiddenResults.hidden = true;
    return matches.length;
  }
  const badgeText = profileSwitch?.dataset.hiddenBadge || "";
  const fragment = document.createDocumentFragment();
  for (const tool of matches) fragment.append(buildHiddenLink(tool, badgeText));
  hiddenResults.append(fragment);
  hiddenResults.hidden = false;
  return matches.length;
}

function updateProfileNotice(tool) {
  if (!profileNotice || !profileNoticeText) return;
  const hiddenIds = hiddenIdsOf(catalogCache);
  if (tool && hiddenIds.has(tool) && catalogCache) {
    const meta = catalogCache.all.find(item => item.id === tool);
    const template = profileNotice.dataset.template || "";
    profileNoticeText.textContent = template.replace("{name}", meta ? meta.name : tool);
    profileNotice.hidden = false;
  } else {
    profileNotice.hidden = true;
  }
}

function setProfileStatus(text) {
  if (profileStatus) profileStatus.textContent = text || "";
}

function rewriteLanguageHref(profileId) {
  if (!language) return;
  const raw = language.getAttribute("href") || "/";
  const base = raw.split("#")[0];
  language.setAttribute(
    "href",
    languageHrefForProfile(base, profileId, location.hash, location.origin)
  );
}

function updateProfileUrl() {
  if (typeof history === "undefined" || !history.replaceState) return;
  history.replaceState(null, "", profileUrlFor(location.href, currentProfile, location.hash));
}

function applyCatalog(catalog) {
  catalogCache = catalog;
  if (navGroups && typeof navGroups.replaceChildren === "function") {
    navGroups.replaceChildren();
    const fragment = document.createDocumentFragment();
    for (const group of catalog.groups) {
      fragment.append(buildGroupDetails(group, catalog.profile.id));
    }
    navGroups.append(fragment);
  }
  if (shortcutsBox && typeof shortcutsBox.replaceChildren === "function") {
    shortcutsBox.replaceChildren();
    const fragment = document.createDocumentFragment();
    for (const tool of catalog.quick) fragment.append(buildShortcut(tool));
    shortcutsBox.append(fragment);
  }
  const countEl = document.querySelector(".category-label span");
  if (countEl && catalog.all) countEl.textContent = String(catalog.all.length);
  if (profileSwitch) profileSwitch.value = catalog.profile.id;
  currentProfile = catalog.profile.id;
  rewriteLanguageHref(currentProfile);
}

async function fetchAndApplyProfile(profileId, {syncUrl = true} = {}) {
  if (!profileSwitch) return;
  profileController?.abort();
  const controller = new AbortController();
  profileController = controller;
  const previous = currentProfile;
  profileSwitch.disabled = true;
  setProfileStatus(profileSwitch.dataset.loading || "");
  try {
    const lang = document.documentElement.lang || "zh-CN";
    const response = await fetch(
      `/api/catalog?profile=${encodeURIComponent(profileId)}&lang=${encodeURIComponent(lang)}`,
      {signal: controller.signal}
    );
    if (!response.ok) throw new Error(`catalog_${response.status}`);
    const catalog = await response.json();
    if (controller.signal.aborted) return;
    applyCatalog(catalog);
    remember("toolbox.profile", currentProfile);
    if (syncUrl) updateProfileUrl();
    filterTools();
    selectTool();
    // 视角 catalog 可能携带新的参数 schema；同工具未触发切换分支时也按当前 schema 重放。
    if (active) restorePanelDraft(active);
    setProfileStatus("");
  } catch (error) {
    if (error && error.name === "AbortError") return;
    // 失败回退下拉框到原视角；服务端 SSR 导航保持可用，不整页刷新。
    if (profileSwitch) profileSwitch.value = previous;
    setProfileStatus(profileSwitch?.dataset.failed || "");
  } finally {
    if (!controller.signal.aborted && profileSwitch) profileSwitch.disabled = false;
  }
}

function switchProfile(profileId) {
  if (!profileSwitch || !profileId || profileId === currentProfile) return;
  flushActiveDraft();
  void fetchAndApplyProfile(profileId);
}

function initProfiles() {
  // 无真实下拉框（node vm 桩）时整体跳过，保证旧测试加载 app.js 不报错。
  if (!profileSwitch || !profileSwitch.options || !profileSwitch.options.length) return;
  const available = Array.from(profileSwitch.options).map(option => option.value);
  const urlProfile = new URLSearchParams(location.search).get("profile");
  const storedProfile = preference("toolbox.profile");
  const initial = resolveInitialProfile({urlProfile, storedProfile, available});
  currentProfile = initial;
  if (profileSwitch.value !== initial) profileSwitch.value = initial;
  // restoreLanguage() 可能立刻 location.replace，先把 profile 写进语言链接。
  rewriteLanguageHref(initial);
  // 预取当前视角 catalog：hidden 搜索/直达提示依赖 all+hidden；失败保留 SSR 导航。
  void fetchAndApplyProfile(initial, {syncUrl: true});
}

if (profileSwitch) {
  profileSwitch.addEventListener("change", () => switchProfile(profileSwitch.value));
}
if (profileNoticeGeneral) {
  profileNoticeGeneral.addEventListener("click", () => {
    // F6：「查看全部工具」必须名副其实——先清空搜索词并立即复位旧导航
    // （hidden 容器收起、计数/展开态还原），再切 general；applyCatalog 后会再 filterTools。
    if (search) {
      search.value = "";
    }
    filterTools();
    switchProfile(PROFILE_GENERAL);
  });
}

// 供 tests/js/app_profiles.test.mjs 在 vm 中直接测试纯函数。
if (typeof window !== "undefined") {
  window.ToolboxProfiles = {
    GENERAL_ID: PROFILE_GENERAL,
    resolveInitialProfile,
    hiddenIdsOf,
    filterHiddenTools,
    languageHrefForProfile,
    profileUrlFor,
    withProfileParam,
  };
}

search.addEventListener("input", filterTools);
window.addEventListener("hashchange", selectTool);
initProfiles();
filterTools();
selectTool();
restoreLanguage();
