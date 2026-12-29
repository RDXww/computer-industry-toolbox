import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

/*
 * Phase2 事项2：专业视角投影层前端纯函数测试。
 * 在 vm 中加载真实 toolbox/web/static/app.js（最小 DOM 桩），
 * 驱动 window.ToolboxProfiles 上的纯函数：初始视角解析、hidden 过滤、
 * 语言/URL 链接的 profile 参数保持。DOM 渲染与 fetch 切换由 Python SSR
 * 测试与后续浏览器跨平台审核覆盖。
 */
const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(
  join(here, "..", "..", "toolbox", "web", "static", "app.js"),
  "utf8",
);

function makeElement() {
  const listeners = {};
  let textContent = "";
  return {
    dataset: {},
    hidden: false,
    open: false,
    disabled: false,
    value: "",
    options: undefined,
    get textContent() {
      return textContent;
    },
    set textContent(value) {
      textContent = value == null ? "" : String(value);
    },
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

function loadApp() {
  const bySelector = new Map();
  const elementFor = (selector) => {
    if (!bySelector.has(selector)) bySelector.set(selector, makeElement());
    return bySelector.get(selector);
  };
  const documentStub = {
    documentElement: { dataset: {}, lang: "zh-CN" },
    querySelector: elementFor,
    querySelectorAll: () => [],
    createElement: () => makeElement(),
    createElementNS: () => makeElement(),
    createDocumentFragment: () => makeElement(),
    addEventListener() {},
  };
  const sandbox = {
    document: documentStub,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: { getItem: () => null, setItem() {} },
    location: { search: "", hash: "", href: "http://127.0.0.1:8846/", origin: "http://127.0.0.1:8846", replace() {} },
    history: { replaceState() {} },
    performance: { now: () => 0 },
    URL,
    URLSearchParams,
    Set,
    console,
    window: { addEventListener() {}, scrollTo() {} },
  };
  vm.runInNewContext(source, sandbox, { filename: "app.js" });
  return sandbox.window.ToolboxProfiles;
}

const AVAILABLE = ["general", "student", "frontend", "ops", "security"];

test("resolveInitialProfile: URL > localStorage > general", () => {
  const P = loadApp();
  assert.equal(
    P.resolveInitialProfile({ urlProfile: "ops", storedProfile: "student", available: AVAILABLE }),
    "ops",
  );
  // 非法 URL 不静默采用，回退 localStorage。
  assert.equal(
    P.resolveInitialProfile({ urlProfile: "bogus", storedProfile: "ops", available: AVAILABLE }),
    "ops",
  );
  assert.equal(
    P.resolveInitialProfile({ urlProfile: null, storedProfile: "frontend", available: AVAILABLE }),
    "frontend",
  );
  // 非法存储值回退 general。
  assert.equal(
    P.resolveInitialProfile({ urlProfile: null, storedProfile: "nope", available: AVAILABLE }),
    "general",
  );
  assert.equal(P.resolveInitialProfile({ available: AVAILABLE }), "general");
  // 空字符串视为缺失；available 为空时防御性回退 general。
  assert.equal(
    P.resolveInitialProfile({ urlProfile: "", storedProfile: "", available: AVAILABLE }),
    "general",
  );
  assert.equal(P.resolveInitialProfile({ available: [] }), "general");
  // 缺参不抛错。
  assert.equal(P.resolveInitialProfile(), "general");
});

test("hiddenIdsOf maps catalog.hidden to a Set", () => {
  const P = loadApp();
  assert.deepEqual([...P.hiddenIdsOf({ hidden: [{ id: "a" }, { id: "b" }] })], ["a", "b"]);
  assert.equal(P.hiddenIdsOf(null).size, 0);
  assert.equal(P.hiddenIdsOf({}).size, 0);
  assert.equal(P.hiddenIdsOf({ hidden: "not-array" }).size, 0);
});

test("filterHiddenTools only returns hidden matches across id/zh/en, case-insensitive", () => {
  const P = loadApp();
  const all = [
    { id: "encoding.morse", name_zh: "摩斯密码", name_en: "Morse Code" },
    { id: "misc.color", name_zh: "取色器", name_en: "Color Picker" },
    { id: "encoding.base64", name_zh: "Base64 编码", name_en: "Base64 Encode" },
  ];
  const hidden = new Set(["encoding.morse", "misc.color"]);
  // vm 上下文返回的数组属于另一 realm，用 Array.from 归一化到测试 realm 再比较。
  const ids = (result) => Array.from(result, (tool) => tool.id);

  assert.deepEqual(
    ids(P.filterHiddenTools(all, "morse", hidden)),
    ["encoding.morse"],
  );
  assert.deepEqual(
    ids(P.filterHiddenTools(all, "摩斯", hidden)),
    ["encoding.morse"],
  );
  assert.deepEqual(
    ids(P.filterHiddenTools(all, "color", hidden)),
    ["misc.color"],
  );
  // 大小写不敏感。
  assert.deepEqual(
    ids(P.filterHiddenTools(all, "MORSE", hidden)),
    ["encoding.morse"],
  );
  // 非 hidden 工具即使命中也不进 hidden 结果。
  assert.deepEqual(ids(P.filterHiddenTools(all, "base64", hidden)), []);
  // 空查询/异常入参返回空数组。
  assert.deepEqual(ids(P.filterHiddenTools(all, "  ", hidden)), []);
  assert.deepEqual(ids(P.filterHiddenTools(null, "x", hidden)), []);
  // hidden 也接受数组形态。
  assert.deepEqual(
    ids(P.filterHiddenTools(all, "morse", ["encoding.morse"])),
    ["encoding.morse"],
  );
});

test("languageHrefForProfile keeps lang/hash and normalizes general without profile", () => {
  const P = loadApp();
  const origin = "http://127.0.0.1:8846";

  assert.equal(
    P.languageHrefForProfile("/?lang=en", "ops", "#crypto.jwt", origin),
    "/?lang=en&profile=ops#crypto.jwt",
  );
  // general 必须删除 profile 参数（旧 URL 契约），保留 lang 与工具 hash。
  assert.equal(
    P.languageHrefForProfile("/?lang=en&profile=ops", "general", "#x", origin),
    "/?lang=en#x",
  );
  // 切换视角替换旧 profile 值而不是追加重复参数。
  assert.equal(
    P.withProfileParam("/?lang=zh-CN&profile=student", "security", "", origin),
    "/?lang=zh-CN&profile=security",
  );
  // 无 hash 时不追加空 #。
  assert.equal(
    P.languageHrefForProfile("/?lang=en", "student", null, origin),
    "/?lang=en&profile=student",
  );
  // 绝对 URL 输入只返回 path+query+hash。
  assert.equal(
    P.profileUrlFor("http://127.0.0.1:8846/?lang=en#x", "ops", "#x"),
    "/?lang=en&profile=ops#x",
  );
  // 已有 hash 被新 hash 覆盖，避免残留旧工具锚点。
  assert.equal(
    P.withProfileParam("/?lang=en&profile=ops#old-tool", "general", "#new-tool", origin),
    "/?lang=en#new-tool",
  );
});

test("source guard: profile never enters /api/run body and no innerHTML sink", () => {
  assert.match(source, /window\.ToolboxProfiles/);
  assert.match(source, /\/api\/catalog\?profile=/);
  assert.match(source, /new AbortController\(\)/);
  assert.match(source, /remember\("toolbox\.profile"/);
  assert.doesNotMatch(source, /\.innerHTML\b/);
  // 运行请求体仍严格只有 tool/args（profile 仅存在于 catalog GET 与 URL 查询）。
  assert.match(source, /JSON\.stringify\(\{tool: active\.dataset\.tool, args\}\)/);
  assert.doesNotMatch(source, /JSON\.stringify\(\{tool:[^}]*profile/);
});
