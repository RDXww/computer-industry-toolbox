import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

/*
 * secret 字段回归：
 * 1) 仅在响应 ok:true 后清空当前表单内全部密码框并复位显隐按钮；
 * 2) ok:false / 网络错误信封保留输入，便于修正；
 * 3) 显隐按钮事件委托切换 type/aria；
 * 4) 源码级守卫：构造 args 的循环内不得立即清空，secret 不得进入存储。
 */
const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(
  join(here, "..", "..", "toolbox", "web", "static", "app.js"),
  "utf8",
);

function makeElement() {
  const listeners = {};
  return {
    dataset: {},
    hidden: false,
    open: false,
    disabled: false,
    value: "",
    type: "",
    textContent: "",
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
    removeAttribute() {},
    append() {},
    prepend() {},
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

function makeSecretControl({ value = "s3cr3t-value", showLabel = "显示密码", hideLabel = "隐藏密码" } = {}) {
  const input = { type: "password", value, name: "password" };
  const field = {
    querySelector(selector) {
      if (selector.includes("input")) return input;
      return null;
    },
  };
  const button = {
    dataset: { showLabel, hideLabel },
    ariaPressed: "false",
    ariaLabel: showLabel,
    textContent: showLabel,
    setAttribute(name, val) {
      if (name === "aria-pressed") this.ariaPressed = val;
      if (name === "aria-label") this.ariaLabel = val;
    },
    getAttribute(name) {
      return name === "aria-pressed" ? this.ariaPressed : this.ariaLabel;
    },
    closest(selector) {
      if (selector.includes("data-toggle-secret")) return this;
      return selector === ".secret-field" ? field : null;
    },
    parentElement: field,
  };
  return { input, button, field };
}

function makeForm(controls) {
  const inputs = controls.map((c) => c.input);
  const buttons = controls.map((c) => c.button);
  return {
    elements: [],
    reset() {},
    querySelectorAll(selector) {
      if (selector.includes("input") && selector.includes("password")) return inputs;
      if (selector.includes("data-toggle-secret")) return buttons;
      return [];
    },
  };
}

function loadApp() {
  const docListeners = {};
  const documentStub = {
    documentElement: { dataset: {}, lang: "zh-CN" },
    querySelector: () => makeElement(),
    querySelectorAll: () => [],
    addEventListener(type, handler) {
      (docListeners[type] ??= []).push(handler);
    },
  };
  const sandbox = {
    document: documentStub,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: { getItem: () => null, setItem() {} },
    sessionStorage: { getItem: () => null, setItem() {} },
    location: { search: "", hash: "", href: "", replace() {} },
    performance: { now: () => 0 },
    URLSearchParams,
    window: { addEventListener() {}, scrollTo() {} },
    console,
  };
  vm.runInNewContext(source, sandbox, { filename: "app.js" });
  return { secrets: sandbox.window.ToolboxSecrets, docListeners };
}

test("ok:true clears every password input and resets toggle buttons", () => {
  const { secrets } = loadApp();
  const a = makeSecretControl({ value: "first-secret" });
  const b = makeSecretControl({ value: "second-secret", showLabel: "Show password", hideLabel: "Hide password" });
  // 第二个按钮模拟用户已切换到明文展示态。
  b.input.type = "text";
  b.button.ariaPressed = "true";
  b.button.textContent = "Hide password";
  b.button.ariaLabel = "Hide password";
  const form = makeForm([a, b]);

  const cleared = secrets.clearSecretsAfterResponse({ ok: true, result: {} }, form);
  assert.equal(cleared, true);
  assert.equal(a.input.value, "");
  assert.equal(b.input.value, "");
  assert.equal(a.input.type, "password");
  assert.equal(b.input.type, "password");
  assert.equal(a.button.ariaPressed, "false");
  assert.equal(a.button.textContent, "显示密码");
  assert.equal(a.button.ariaLabel, "显示密码");
  assert.equal(b.button.ariaPressed, "false");
  assert.equal(b.button.textContent, "Show password");
  assert.equal(b.button.ariaLabel, "Show password");
});

test("ok:false and network-error envelopes retain secret inputs", () => {
  const { secrets } = loadApp();
  const control = makeSecretControl({ value: "keep-me" });
  const form = makeForm([control]);

  assert.equal(secrets.clearSecretsAfterResponse({ ok: false, error: { code: "invalid_salt" } }, form), false);
  assert.equal(control.input.value, "keep-me");
  assert.equal(control.button.ariaPressed, "false");

  assert.equal(
    secrets.clearSecretsAfterResponse({ ok: false, error: { code: "request_failed" } }, form),
    false,
  );
  assert.equal(control.input.value, "keep-me");

  assert.equal(secrets.clearSecretsAfterResponse(null, form), false);
  assert.equal(control.input.value, "keep-me");
});

test("200 business-false result (valid/match=false) still clears because envelope ok:true", () => {
  // N-6 裁定的保守策略：清空只看 HTTP 信封 ok:true；PBKDF2 match=false、
  // TOTP/JWT valid=false 都是 200 + ok:true 业务结果，密码框同样清空。
  const { secrets } = loadApp();
  const a = makeSecretControl({ value: "wrong-password" });
  const b = makeSecretControl({ value: "wrong-code" });
  const form = makeForm([a, b]);

  const cleared = secrets.clearSecretsAfterResponse(
    { ok: true, result: { valid: false, reason: "bad_signature" } },
    form,
  );
  assert.equal(cleared, true);
  assert.equal(a.input.value, "");
  assert.equal(b.input.value, "");

  // 同口径覆盖 PBKDF2 match=false。
  const c = makeSecretControl({ value: "wrong-pbkdf2-password" });
  const form2 = makeForm([c]);
  assert.equal(
    secrets.clearSecretsAfterResponse({ ok: true, result: { match: false } }, form2),
    true,
  );
  assert.equal(c.input.value, "");
});

test("clearSecretInputs directly empties inputs and resetSecretToggle restores label", () => {
  const { secrets } = loadApp();
  const control = makeSecretControl();
  control.input.type = "text";
  control.button.ariaPressed = "true";
  control.button.textContent = "隐藏密码";
  const form = makeForm([control]);

  secrets.clearSecretInputs(form);
  assert.equal(control.input.value, "");
  assert.equal(control.input.type, "password");
  assert.equal(control.button.ariaPressed, "false");
  assert.equal(control.button.textContent, "显示密码");

  // resetSecretToggle 可单独调用，且不依赖按钮父级结构之外的状态。
  control.input.type = "text";
  secrets.resetSecretToggle(control.button);
  assert.equal(control.input.type, "password");
  assert.equal(control.button.getAttribute("aria-pressed"), "false");
});

test("document click delegation toggles password visibility and aria state", () => {
  const { docListeners } = loadApp();
  const clickHandlers = docListeners.click ?? [];
  assert.ok(clickHandlers.length >= 1, "app.js 应注册 document click 委托");

  const control = makeSecretControl();
  const event = { target: control.button, preventDefault() {} };

  for (const handler of clickHandlers) handler(event);
  assert.equal(control.input.type, "text");
  assert.equal(control.button.getAttribute("aria-pressed"), "true");
  assert.equal(control.button.textContent, "隐藏密码");
  assert.equal(control.button.getAttribute("aria-label"), "隐藏密码");

  for (const handler of clickHandlers) handler(event);
  assert.equal(control.input.type, "password");
  assert.equal(control.button.getAttribute("aria-pressed"), "false");
  assert.equal(control.button.textContent, "显示密码");
});

test("source guards: args loop does not clear; success branch wires clearing; no secret storage", () => {
  // 构造 args 的循环区间（for...active.elements 到 fetch 之前）不得清空输入。
  const loopStart = source.indexOf("for (const field of active.elements)");
  const fetchStart = source.indexOf("await fetch(");
  assert.ok(loopStart > 0 && fetchStart > loopStart);
  const loopRegion = source.slice(loopStart, fetchStart);
  assert.ok(loopRegion.includes("args[field.name]"), "循环应完成 args 捕获");
  assert.ok(!loopRegion.includes(".value = \"\""), "构造 args 时不得立即清空密码框");

  // 成功分支必须调用清空，失败 catch 分支不得清空。
  const submitStart = source.indexOf('form.addEventListener("submit"');
  const submitRegion = source.slice(submitStart);
  const successCall = submitRegion.indexOf("clearSecretsAfterResponse(data, active)");
  const catchStart = submitRegion.indexOf("} catch {");
  assert.ok(successCall > 0, "成功响应后应调用 clearSecretsAfterResponse");
  assert.ok(catchStart > successCall, "catch 分支位于成功调用之后");
  assert.ok(
    !submitRegion.slice(catchStart).includes("clearSecret"),
    "网络错误 catch 分支不得清空密码框",
  );

  // secret 不得进入 Web Storage；现有 localStorage 仅用于语言/主题偏好。
  // （注释中提及 sessionStorage 不算使用，故匹配真实 API 调用形式。）
  assert.ok(!/sessionStorage\s*[.\[]/.test(source), "不得使用 sessionStorage 保存任何状态");
  const setItemCalls = [...source.matchAll(/localStorage\.setItem\(([^,]+),/g)].map((m) => m[1].trim());
  assert.deepEqual(setItemCalls, ["key"], "setItem 只应出现在 remember(key, value) 封装内");
  const rememberKeys = [...source.matchAll(/remember\(([^,]+),/g)].map((m) => m[1].trim());
  // toolbox.profile 为视角偏好（非敏感），与语言/主题同走 remember 封装；
  // 密码/secret/token 相关键仍被下一条正则禁止进入存储。
  assert.deepEqual(
    rememberKeys.sort(),
    ['"toolbox.profile"', '"toolbox.theme"', "key", "languageKey"],
  );
  assert.ok(!/password|secret|token/i.test(rememberKeys.join(" ")));
});
