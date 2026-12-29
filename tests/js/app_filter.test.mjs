import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

/*
 * X-N2 回归：在 vm 中加载真实的 toolbox/web/static/app.js，
 * 用最小 DOM 桩驱动 #search 的 input 事件，验证零匹配分组显式折叠、
 * 清空搜索后由 wasOpen 恢复原有展开状态。
 *
 * M1/F1 回归：带徽标组（student.stu-crypto / security.sec-crypto 形态）
 * 的 summary 内同时存在 .group-badge 与 .group-count 两个 span，
 * filterTools() 只能写计数节点，徽标文本在加载/搜索/清空后必须保持不变。
 *
 * F6 回归：#profile-notice-general「查看全部工具」点击后先清空搜索词、
 * 立即 filterTools 复位旧导航，再切换 general。
 */
const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, "..", "..", "toolbox", "web", "static", "app.js"), "utf8");

function makeElement() {
  const listeners = {};
  let textContent = "";
  return {
    dataset: {},
    hidden: false,
    open: false,
    disabled: false,
    value: "",
    get textContent() {
      return textContent;
    },
    set textContent(value) {
      textContent = value == null ? "" : String(value);
    },
    innerHTML: "",
    href: "",
    hash: "",
    lang: "zh-CN",
    classList: { add() {}, remove() {}, toggle() {} },
    listeners,
    addEventListener(type, handler) {
      (listeners[type] ??= []).push(handler);
    },
    dispatch(type, event = {}) {
      for (const handler of listeners[type] ?? []) handler(event);
    },
    setAttribute() {},
    getAttribute() {
      return null;
    },
    removeAttribute() {},
    append() {},
    prepend() {},
    replaceChildren() {},
    remove() {},
    close() {},
    showModal() {},
    focus() {},
    click() {},
    reset() {},
    querySelector() {
      return makeElement();
    },
    querySelectorAll() {
      return [];
    },
    closest() {
      return null;
    },
    elements: [],
  };
}

function makeLink(searchText) {
  const link = makeElement();
  link.dataset.search = searchText;
  return link;
}

function makeGroup(id, initiallyOpen, searchTexts, { badge = null } = {}) {
  const group = makeElement();
  group.open = initiallyOpen;
  group.dataset.group = id;
  const links = searchTexts.map(makeLink);
  // 真实 DOM 顺序：badge span（可选）在前、计数 span 在后（views._nav_details /
  // app.js buildGroupDetails 同序）。两个节点必须是不同桩，选择器按 class 路由。
  const countSpan = makeElement();
  countSpan.className = "group-count";
  const badgeSpan = makeElement();
  badgeSpan.className = "group-badge";
  if (badge !== null) badgeSpan.textContent = badge;
  group.querySelectorAll = (selector) => (selector === "a" ? links : []);
  group.querySelector = (selector) => {
    if (selector === "summary .group-count") return countSpan;
    if (selector === "summary .group-badge" || selector === ".group-badge") return badgeSpan;
    return makeElement();
  };
  group._links = links;
  group._countSpan = countSpan;
  group._badgeSpan = badgeSpan;
  return group;
}

function loadApp(groups, options = {}) {
  const bySelector = new Map();
  const elementFor = (selector) => {
    if (!bySelector.has(selector)) bySelector.set(selector, makeElement());
    return bySelector.get(selector);
  };
  if (options.profileValue) elementFor("#profile-switch").value = options.profileValue;
  const documentStub = {
    documentElement: { dataset: {}, lang: "zh-CN" },
    querySelector: elementFor,
    querySelectorAll: (selector) => {
      if (selector === "nav details") return groups;
      return [];
    },
    createElement: () => makeElement(),
    createElementNS: () => makeElement(),
    createDocumentFragment: () => makeElement(),
    addEventListener() {},
  };
  const sandbox = {
    document: documentStub,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: { getItem: () => null, setItem() {} },
    location: { search: "", hash: "", href: "http://127.0.0.1:8850/", origin: "http://127.0.0.1:8850", replace() {} },
    history: { replaceState() {} },
    performance: { now: () => 0 },
    URL,
    URLSearchParams,
    AbortController,
    fetch: options.fetchImpl,
    window: { addEventListener() {}, scrollTo() {} },
    console,
  };
  vm.runInNewContext(source, sandbox, { filename: "app.js" });
  return {
    search: elementFor("#search"),
    noMatches: elementFor("#no-matches"),
    profileSwitch: elementFor("#profile-switch"),
    noticeGeneral: elementFor("#profile-notice-general"),
    groups,
  };
}

function cryptoTexts(total, jwtIndex = 0) {
  const texts = [];
  for (let i = 0; i < total; i += 1) {
    texts.push(i === jwtIndex ? "crypto.jwt JWT 令牌" : `crypto.tool${i} 工具 ${i}`);
  }
  return texts;
}

test("zero-match group collapses explicitly and clear restores wasOpen", () => {
  const groupA = makeGroup("encoding", true, ["encoding.base64 Base64 编码"]);
  const groupB = makeGroup("hash", false, ["hash.md5 MD5 摘要"]);
  const { search, noMatches } = loadApp([groupA, groupB]);

  search.value = "zzz-no-match";
  search.dispatch("input");

  assert.equal(groupA.hidden, true);
  assert.equal(groupA.open, false);
  assert.equal(groupB.hidden, true);
  assert.equal(groupB.open, false);
  assert.equal(noMatches.hidden, false);
  assert.equal(groupA._countSpan.textContent, "0");

  // 清空搜索：恢复搜索前的展开状态（A 展开、B 折叠）。
  search.value = "";
  search.dispatch("input");
  assert.equal(groupA.hidden, false);
  assert.equal(groupA.open, true);
  assert.equal(groupB.hidden, false);
  assert.equal(groupB.open, false);
  assert.equal(groupA.dataset.wasOpen, undefined);
  assert.equal(groupB.dataset.wasOpen, undefined);
  assert.equal(noMatches.hidden, true);
});

test("matching query opens collapsed group and remembers its prior state", () => {
  const groupA = makeGroup("encoding", true, ["encoding.base64 Base64 编码"]);
  const groupB = makeGroup("hash", false, ["hash.md5 MD5 摘要"]);
  const { search } = loadApp([groupA, groupB]);

  search.value = "base64";
  search.dispatch("input");

  assert.equal(groupA.hidden, false);
  assert.equal(groupA.open, true);
  assert.equal(groupA.dataset.wasOpen, "true");
  assert.equal(groupB.hidden, true);
  assert.equal(groupB.open, false);
  assert.equal(groupB.dataset.wasOpen, "false");
  assert.equal(groupA._countSpan.textContent, "1");
  assert.equal(groupB._countSpan.textContent, "0");

  search.value = "";
  search.dispatch("input");
  assert.equal(groupA.open, true);
  assert.equal(groupB.open, false);
  assert.equal(groupA.dataset.wasOpen, undefined);
  assert.equal(groupB.dataset.wasOpen, undefined);
});

test("M1/F1: badge span is never overwritten; group-count updates on filter and clear", () => {
  // 复刻 security.sec-crypto（14，带「新」徽标）与 student.stu-crypto（13）。
  const secCrypto = makeGroup("sec-crypto", true, cryptoTexts(14), { badge: "新" });
  const stuCrypto = makeGroup("stu-crypto", true, cryptoTexts(13), { badge: "新" });
  // 无徽标控制组（sec-encoding 形态，8 个链接，均不命中 jwt）。
  const plain = makeGroup(
    "sec-encoding", true,
    Array.from({ length: 8 }, (_, i) => `encoding.tool${i} 编码 ${i}`),
  );
  const { search } = loadApp([secCrypto, stuCrypto, plain]);

  // ① 初始 loadApp 时脚本末尾已执行一次 filterTools()：徽标保持「新」，计数为总数。
  assert.equal(secCrypto._badgeSpan.textContent, "新");
  assert.equal(stuCrypto._badgeSpan.textContent, "新");
  assert.equal(secCrypto._countSpan.textContent, "14");
  assert.equal(stuCrypto._countSpan.textContent, "13");
  assert.equal(plain._countSpan.textContent, "8");

  // ② 输入命中词：计数更新为可见数，徽标文本不变；无徽标组照常归零。
  search.value = "jwt";
  search.dispatch("input");
  assert.equal(secCrypto._countSpan.textContent, "1");
  assert.equal(stuCrypto._countSpan.textContent, "1");
  assert.equal(plain._countSpan.textContent, "0");
  assert.equal(secCrypto._badgeSpan.textContent, "新");
  assert.equal(stuCrypto._badgeSpan.textContent, "新");
  assert.equal(secCrypto.hidden, false);
  assert.equal(plain.hidden, true);

  // ③ 清空后计数恢复总数，徽标仍为「新」（旧缺陷下徽标会被永久写成数字）。
  search.value = "";
  search.dispatch("input");
  assert.equal(secCrypto._countSpan.textContent, "14");
  assert.equal(stuCrypto._countSpan.textContent, "13");
  assert.equal(plain._countSpan.textContent, "8");
  assert.equal(secCrypto._badgeSpan.textContent, "新");
  assert.equal(stuCrypto._badgeSpan.textContent, "新");
  assert.equal(secCrypto.hidden, false);
  assert.equal(plain.hidden, false);
});

test("F6: 'view all tools' clears search and refilters before switching to general", async () => {
  const secCrypto = makeGroup("sec-crypto", true, cryptoTexts(14), { badge: "新" });
  const fetchCalls = [];
  const catalog = {
    profile: { id: "general" },
    groups: [
      {
        id: "encoding", icon: "encoding", name: "Encoding", collapsed: false, badge: null,
        tools: [{ id: "encoding.base64", name: "Base64", name_zh: "Base64", name_en: "Base64" }],
      },
    ],
    hidden: [],
    all: [{ id: "encoding.base64", name: "Base64", name_zh: "Base64", name_en: "Base64" }],
    quick: [{ id: "encoding.base64", name: "Base64", name_zh: "Base64", name_en: "Base64" }],
  };
  const { search, profileSwitch, noticeGeneral } = loadApp([secCrypto], {
    profileValue: "security",
    fetchImpl: async (url) => {
      fetchCalls.push(url);
      return { ok: true, json: async () => catalog };
    },
  });

  search.value = "jwt";
  search.dispatch("input");
  assert.equal(secCrypto._countSpan.textContent, "1");

  noticeGeneral.dispatch("click");

  // 同步阶段：搜索词立即清空，旧导航在 switchProfile 的 fetch 之前先复位。
  assert.equal(search.value, "");
  assert.equal(secCrypto._countSpan.textContent, "14");

  // 等待 fetchAndApplyProfile 的微任务链完成。
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(profileSwitch.value, "general");
  assert.equal(fetchCalls.length, 1);
  assert.match(fetchCalls[0], /\/api\/catalog\?profile=general/);
});
