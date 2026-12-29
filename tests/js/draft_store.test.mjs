import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const here = dirname(fileURLToPath(import.meta.url));
const projectRoot = join(here, "..", "..");
const require = createRequire(import.meta.url);
const Draft = require(join(projectRoot, "toolbox", "web", "static", "draft-store.js"));

const SCHEMA = [
  { key: "text", type: "text" },
  { key: "mode", type: "enum", choices: ["encode", "decode"] },
  { key: "enabled", type: "bool" },
  { key: "count", type: "int" },
  { key: "password", type: "secret" },
  { key: "code", type: "secret" },
  { key: "token", type: "text" },
  { key: "api_key", type: "text" },
  { key: "passwd", type: "text" },
  { key: "credential", type: "text" },
];

function memoryStorage(initial) {
  return Draft.createMemoryStorage(initial);
}

test("save/load round-trip keeps non-sensitive values and isolates tools", () => {
  const storage = memoryStorage();
  const store = Draft.createDraftStore(storage);

  store.saveTool("encoding.base64", {
    text: "hello",
    mode: "encode",
    enabled: true,
    count: "3",
  }, SCHEMA);
  store.saveTool("crypto.jwt", {
    text: "payload",
    mode: "decode",
    enabled: false,
    count: 7,
  }, SCHEMA);

  const first = store.loadTool("encoding.base64", SCHEMA).values;
  const second = store.loadTool("crypto.jwt", SCHEMA).values;
  assert.deepEqual({ ...first }, { text: "hello", mode: "encode", enabled: true, count: "3" });
  assert.deepEqual({ ...second }, { text: "payload", mode: "decode", enabled: false, count: "7" });
  assert.deepEqual(store.listToolIds().sort(), ["crypto.jwt", "encoding.base64"]);

  const raw = storage.getItem(Draft.STORAGE_KEY);
  assert.ok(raw.includes("encoding.base64"));
  assert.ok(raw.includes("crypto.jwt"));
  assert.ok(raw.includes("hello"));
  assert.ok(raw.includes("payload"));
});

test("empty numeric input is preserved as an explicit empty control value", () => {
  const storage = memoryStorage();
  const store = Draft.createDraftStore(storage);

  const saved = store.saveTool("encoding.base64", { text: "hello", count: "" }, SCHEMA);
  assert.equal(saved.count, "");
  const loaded = store.loadTool("encoding.base64", SCHEMA);
  assert.equal(loaded.values.count, "");
});

test("secret schema and sensitive key names are filtered before serialization", () => {
  const secretValue = "super-secret-value-9f3a";
  const tokenValue = "token-value-2b7c";
  const apiKeyValue = "api-key-value-1d8e";
  const passwordValue = "password-value-6a21";
  const passwdValue = "passwd-value-0c44";
  const credentialValue = "credential-value-77aa";
  const codeValue = "123456";
  const storage = memoryStorage();
  const store = Draft.createDraftStore(storage);

  const saved = store.saveTool("crypto.jwt", {
    text: "safe-text",
    mode: "encode",
    password: passwordValue,
    code: codeValue,
    token: tokenValue,
    api_key: apiKeyValue,
    passwd: passwdValue,
    credential: credentialValue,
  }, SCHEMA);

  assert.deepEqual({ ...saved }, { text: "safe-text", mode: "encode" });
  const raw = storage.getItem(Draft.STORAGE_KEY);
  for (const forbidden of [
    secretValue, tokenValue, apiKeyValue, passwordValue, passwdValue,
    credentialValue, codeValue,
  ]) {
    assert.ok(!raw.includes(forbidden), `存储 JSON 不得包含敏感值：${forbidden}`);
  }
  assert.ok(!raw.includes('"password"'));
  assert.ok(!raw.includes('"code"'));
  assert.ok(!raw.includes('"token"'));
  assert.ok(!raw.includes('"api_key"'));
  assert.ok(!raw.includes('"passwd"'));
  assert.ok(!raw.includes('"credential"'));

  const loaded = store.loadTool("crypto.jwt", SCHEMA);
  assert.deepEqual({ ...loaded.values }, { text: "safe-text", mode: "encode" });
  assert.ok(loaded.dropped.includes("password"));
  assert.ok(loaded.dropped.includes("code"));
  assert.ok(loaded.dropped.includes("token"));
  assert.ok(loaded.dropped.includes("api_key"));
});

test("pre-existing sensitive keys in other tool buckets are scrubbed on save", () => {
  const legacySecret = "legacy-nested-secret-8c41";
  const storage = memoryStorage({
    [Draft.STORAGE_KEY]: JSON.stringify({
      version: 1,
      tools: {
        "other.tool": {
          values: { safe: "ok", nested: { token: legacySecret } },
        },
      },
    }),
  });
  const store = Draft.createDraftStore(storage);

  store.saveTool("encoding.base64", { text: "new-draft" }, SCHEMA);
  const raw = storage.getItem(Draft.STORAGE_KEY);
  assert.ok(!raw.includes(legacySecret));
  assert.ok(!raw.includes('"token"'));
  assert.ok(raw.includes("new-draft"));
});

test("unknown, expired and invalid schema fields are dropped on load", () => {
  const storage = memoryStorage({
    [Draft.STORAGE_KEY]: JSON.stringify({
      version: 1,
      tools: {
        "encoding.base64": {
          values: {
            text: "keep",
            mode: "bogus-choice",
            enabled: "yes",
            count: "not-an-int",
            removed_field: "old-value",
            password: "old-password",
          },
        },
      },
    }),
  });
  const store = Draft.createDraftStore(storage);
  const loaded = store.loadTool("encoding.base64", SCHEMA);

  assert.deepEqual({ ...loaded.values }, { text: "keep" });
  assert.ok(loaded.changed);
  for (const key of ["mode", "enabled", "count", "removed_field", "password"]) {
    assert.ok(loaded.dropped.includes(key), `应丢弃字段 ${key}`);
  }

  const pruned = store.pruneTool("encoding.base64", SCHEMA);
  assert.deepEqual({ ...pruned }, { text: "keep" });
  const raw = storage.getItem(Draft.STORAGE_KEY);
  assert.ok(!raw.includes("old-value"));
  assert.ok(!raw.includes("old-password"));
  assert.ok(!raw.includes("bogus-choice"));
});

test("corrupt JSON and unavailable storage degrade safely", () => {
  const storage = memoryStorage({ [Draft.STORAGE_KEY]: "{broken-json" });
  const store = Draft.createDraftStore(storage);
  assert.deepEqual({ ...store.loadTool("encoding.base64", SCHEMA).values }, {});
  assert.doesNotThrow(() => store.saveTool("encoding.base64", { text: "recovered" }, SCHEMA));
  assert.deepEqual({ ...store.loadTool("encoding.base64", SCHEMA).values }, { text: "recovered" });

  const throwingStorage = {
    getItem() { throw new Error("blocked"); },
    setItem() { throw new Error("blocked"); },
    removeItem() { throw new Error("blocked"); },
  };
  const safeStore = Draft.createDraftStore(throwingStorage);
  assert.deepEqual({ ...safeStore.loadTool("x.y", SCHEMA).values }, {});
  assert.doesNotThrow(() => safeStore.saveTool("x.y", { text: "x" }, SCHEMA));
  assert.doesNotThrow(() => safeStore.clearTool("x.y"));
});

test("clearTool removes one bucket and clearAll removes the namespace key", () => {
  const storage = memoryStorage();
  const store = Draft.createDraftStore(storage);
  store.saveTool("a.tool", { text: "a" }, SCHEMA);
  store.saveTool("b.tool", { text: "b" }, SCHEMA);

  assert.equal(store.clearTool("a.tool"), true);
  assert.deepEqual({ ...store.loadTool("a.tool", SCHEMA).values }, {});
  assert.deepEqual({ ...store.loadTool("b.tool", SCHEMA).values }, { text: "b" });
  assert.equal(storage.getItem(Draft.STORAGE_KEY).includes("a.tool"), false);

  store.clearAll();
  assert.equal(storage.getItem(Draft.STORAGE_KEY), null);
  assert.equal(store.clearTool("missing.tool"), true);
});

test("debounce coalesces calls and flush writes the latest pending call", () => {
  const timers = new Map();
  let nextId = 0;
  const calls = [];
  const debounced = Draft.debounce((value) => calls.push(value), 300, {
    setTimeout(fn, ms) {
      const id = ++nextId;
      timers.set(id, {
        ms,
        fn: () => {
          timers.delete(id);
          fn();
        },
      });
      return id;
    },
    clearTimeout(id) {
      timers.delete(id);
    },
  });

  debounced("first");
  debounced("second");
  assert.equal(timers.size, 1);
  assert.equal(debounced.pending(), true);

  const timer = [...timers.values()][0];
  assert.equal(timer.ms, 300);
  timer.fn();
  assert.deepEqual(calls, ["second"]);
  assert.equal(debounced.pending(), false);

  debounced("third");
  debounced.flush("third-flush");
  assert.deepEqual(calls, ["second", "third-flush"]);
  assert.equal(timers.size, 0);
});

test("DOM control schema marks password inputs and collect never reads their values", () => {
  const password = { name: "password", type: "password", value: "do-not-read" };
  const text = { name: "text", type: "textarea", value: "draft" };
  const checkbox = { name: "enabled", type: "checkbox", checked: true };
  const select = {
    name: "mode",
    type: "select-one",
    value: "decode",
    options: [{ value: "encode" }, { value: "decode" }],
  };
  const controls = [password, text, checkbox, select];
  const schema = Draft.schemaFromControls(controls);

  assert.equal(schema.find(field => field.key === "password").type, "secret");
  assert.equal(schema.find(field => field.key === "password").secret, true);
  assert.deepEqual({ ...Draft.collectValues(controls, schema) }, {
    text: "draft",
    enabled: true,
    mode: "decode",
  });
  assert.equal(password.value, "do-not-read");

  const restoredPassword = { ...password, value: "" };
  const restoredText = { ...text, value: "" };
  const restoredCheckbox = { ...checkbox, checked: false };
  const restoredSelect = { ...select, value: "encode" };
  Draft.applyValues(
    [restoredPassword, restoredText, restoredCheckbox, restoredSelect],
    { text: "restored", enabled: false, mode: "decode" },
    schema,
  );
  assert.equal(restoredPassword.value, "");
  assert.equal(restoredText.value, "restored");
  assert.equal(restoredCheckbox.checked, false);
  assert.equal(restoredSelect.value, "decode");
});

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
    getAttribute() { return null; },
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
    querySelector() { return makeElement(); },
    querySelectorAll() { return []; },
    closest() { return null; },
    elements: [],
  };
}

function loadAppWithDraftStore(session) {
  const draftSource = readFileSync(
    join(projectRoot, "toolbox", "web", "static", "draft-store.js"),
    "utf8",
  );
  const appSource = readFileSync(
    join(projectRoot, "toolbox", "web", "static", "app.js"),
    "utf8",
  );

  const password = { name: "password", type: "password", value: "stale-password" };
  const payload = { name: "payload", type: "textarea", value: "" };
  const mode = {
    name: "mode",
    type: "select-one",
    value: "decode",
    options: [{ value: "decode" }, { value: "sign" }],
  };
  const verify = { name: "verify_exp", type: "checkbox", checked: true };
  const controls = [password, payload, mode, verify];
  const panel = makeElement();
  panel.dataset.tool = "crypto.jwt";
  panel.querySelectorAll = selector => {
    if (selector.includes("password")) return [password];
    if (selector.includes("input, textarea, select")) return controls;
    return [];
  };

  const form = makeElement();
  form.querySelectorAll = selector => (selector.includes("password") ? [password] : []);

  const documentStub = {
    documentElement: { dataset: {}, lang: "zh-CN" },
    visibilityState: "visible",
    querySelector(selector) {
      if (selector === "#tool-form") return form;
      if (selector === "#profile-switch") return null;
      return makeElement();
    },
    querySelectorAll(selector) {
      if (selector === "fieldset") return [panel];
      return [];
    },
    addEventListener() {},
  };

  const sandbox = {
    console,
    document: documentStub,
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    localStorage: memoryStorage(),
    sessionStorage: session,
    location: { search: "", hash: "#crypto.jwt", href: "http://127.0.0.1/", replace() {} },
    history: { replaceState() {} },
    performance: { now: () => 0 },
    URL,
    URLSearchParams,
    AbortController,
    setTimeout,
    clearTimeout,
    addEventListener() {},
    scrollTo() {},
    fetch() {
      throw new Error("draft restore must not trigger fetch");
    },
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(draftSource, sandbox, { filename: "draft-store.js" });
  vm.runInContext(appSource, sandbox, { filename: "app.js" });

  return { sandbox, panel, password, payload, mode, verify, session };
}

test("app restore applies non-secret draft, clears password, and never fetches", () => {
  const session = memoryStorage({
    [Draft.STORAGE_KEY]: JSON.stringify({
      version: 1,
      tools: {
        "crypto.jwt": {
          values: {
            payload: "restored payload",
            mode: "sign",
            password: "forged-password",
            token: "forged-token",
          },
        },
      },
    }),
  });
  const harness = loadAppWithDraftStore(session);

  assert.equal(harness.payload.value, "restored payload");
  assert.equal(harness.mode.value, "sign");
  assert.equal(harness.password.value, "");
  const rawAfterLoad = session.getItem(Draft.STORAGE_KEY);
  assert.ok(!rawAfterLoad.includes("forged-password"));
  assert.ok(!rawAfterLoad.includes("forged-token"));

  harness.payload.value = "typed after restore";
  harness.password.value = "typed-secret";
  harness.sandbox.window.ToolboxDraftsApp.savePanelDraft(harness.panel);
  const rawAfterSave = session.getItem(Draft.STORAGE_KEY);
  assert.ok(!rawAfterSave.includes("typed-secret"));
  assert.ok(rawAfterSave.includes("typed after restore"));

  harness.payload.value = "";
  harness.mode.value = "decode";
  harness.password.value = "another-stale-password";
  harness.sandbox.window.ToolboxDraftsApp.restorePanelDraft(harness.panel, { force: true });
  assert.equal(harness.payload.value, "typed after restore");
  assert.equal(harness.mode.value, "sign");
  assert.equal(harness.password.value, "");
});
