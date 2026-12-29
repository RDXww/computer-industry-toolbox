/*
 * 工具表单草稿存储（零 DOM 依赖纯函数 + 安全存储封装）。
 *
 * 设计约束：
 * - 只使用会话级 sessionStorage，与 toolbox.profile / toolbox.theme / toolbox.lang 隔离；
 * - schema 标记为 secret 的字段，以及键名命中敏感词兜底规则的字段，绝不读取/序列化；
 * - 存储结构按 tool id 分桶，读取时按当前 schema 清洗未知、过期与非法字段；
 * - 核心函数不访问 DOM；仅浏览器存储适配读取 globalThis.sessionStorage，
 *   浏览器全局挂载与 Node CommonJS 测试均可使用。
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.ToolboxDrafts = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const STORAGE_KEY = "toolbox.drafts.v1";
  const SCHEMA_VERSION = 1;
  const DEFAULT_DEBOUNCE_MS = 300;
  const TOOL_ID_PATTERN = /^[a-z][a-z0-9_-]*(?:\.[a-z0-9_-]+)*$/;
  const SENSITIVE_KEY_PATTERN = /password|passwd|secret|token|key|credential/i;

  function isPlainObject(value) {
    return value !== null && typeof value === "object" && !Array.isArray(value);
  }

  function hasOwn(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function isSensitiveKey(key) {
    return typeof key === "string" && SENSITIVE_KEY_PATTERN.test(key);
  }

  function isSecretField(field) {
    if (!isPlainObject(field)) return false;
    if (field.type === "secret" || field.secret === true || field.sensitive === true) return true;
    return isSensitiveKey(field.key || field.name || field.id);
  }

  function isValidToolId(toolId) {
    return typeof toolId === "string" && TOOL_ID_PATTERN.test(toolId);
  }

  function emptyRoot() {
    return { version: SCHEMA_VERSION, tools: Object.create(null) };
  }

  function normalizeSchema(schema) {
    if (!Array.isArray(schema)) return [];
    const fields = [];
    for (const raw of schema) {
      if (!isPlainObject(raw)) continue;
      const key = raw.key || raw.name || raw.id;
      if (typeof key !== "string" || !key) continue;
      const field = {
        key,
        type: typeof raw.type === "string" && raw.type ? raw.type : "string",
      };
      if (Array.isArray(raw.choices)) {
        field.choices = raw.choices.map(choice => String(choice));
      }
      if (raw.secret === true) field.secret = true;
      if (raw.sensitive === true) field.sensitive = true;
      fields.push(field);
    }
    return fields;
  }

  function validateValue(field, value) {
    const type = field.type;

    if (type === "bool" || type === "checkbox") {
      return typeof value === "boolean" ? { ok: true, value } : { ok: false };
    }

    if (type === "enum" || type === "select" || type === "radio") {
      if (typeof value !== "string") return { ok: false };
      if (Array.isArray(field.choices) && field.choices.length && !field.choices.includes(value)) {
        return { ok: false };
      }
      return { ok: true, value };
    }

    if (type === "int" || type === "integer") {
      if (typeof value === "string" && value === "") return { ok: true, value: "" };
      if (typeof value === "number" && Number.isInteger(value)) {
        return { ok: true, value: String(value) };
      }
      if (typeof value === "string" && /^[+-]?\d+$/.test(value.trim())) {
        return { ok: true, value: value.trim() };
      }
      return { ok: false };
    }

    if (type === "number" || type === "float" || type === "decimal") {
      if (typeof value === "string" && value === "") return { ok: true, value: "" };
      if (typeof value === "number" && Number.isFinite(value)) {
        return { ok: true, value: String(value) };
      }
      if (typeof value === "string" && value.trim() !== "" && Number.isFinite(Number(value.trim()))) {
        return { ok: true, value: value.trim() };
      }
      return { ok: false };
    }

    if (type === "text" || type === "string" || type === "textarea") {
      return typeof value === "string" ? { ok: true, value } : { ok: false };
    }

    // 前向兼容：未知标量类型可保留；对象/数组/null 等结构不进入草稿。
    if (typeof value === "string" || typeof value === "boolean" ||
        (typeof value === "number" && Number.isFinite(value))) {
      return { ok: true, value };
    }
    return { ok: false };
  }

  function sanitizeValues(values, schema) {
    const fields = normalizeSchema(schema);
    const knownKeys = new Set(fields.map(field => field.key));
    const result = Object.create(null);
    const dropped = [];

    if (isPlainObject(values)) {
      for (const key of Object.keys(values)) {
        if (isSensitiveKey(key) || !knownKeys.has(key)) dropped.push(key);
      }
    } else {
      for (const field of fields) dropped.push(field.key);
      return { values: result, dropped: [...new Set(dropped)] };
    }

    for (const field of fields) {
      if (isSecretField(field)) {
        dropped.push(field.key);
        continue;
      }
      if (!hasOwn(values, field.key)) continue;
      const checked = validateValue(field, values[field.key]);
      if (!checked.ok) {
        dropped.push(field.key);
        continue;
      }
      result[field.key] = checked.value;
    }

    return { values: result, dropped: [...new Set(dropped)] };
  }

  function schemaFromControls(controls) {
    const list = Array.from(controls || []);
    const byName = new Map();

    function ensure(key) {
      if (!byName.has(key)) {
        byName.set(key, { key, choices: [], controlTypes: new Set() });
      }
      return byName.get(key);
    }

    for (const control of list) {
      if (!control || typeof control.name !== "string" || !control.name) continue;
      const key = control.name;
      const rawType = String(control.type || "").toLowerCase();
      const entry = ensure(key);
      entry.controlTypes.add(rawType);

      if (rawType === "password" || isSensitiveKey(key)) {
        entry.type = "secret";
        entry.secret = true;
        continue;
      }
      if (rawType === "checkbox") {
        entry.type = "bool";
        continue;
      }
      if (rawType === "radio") {
        entry.type = "radio";
        if (control.value !== undefined && control.value !== null) {
          const value = String(control.value);
          if (!entry.choices.includes(value)) entry.choices.push(value);
        }
        continue;
      }
      if (rawType === "select-one" || rawType === "select-multiple" ||
          Array.isArray(control.options)) {
        entry.type = "enum";
        const options = Array.isArray(control.options) ? control.options : [];
        for (const option of options) {
          if (option && option.value !== undefined && option.value !== null) {
            const value = String(option.value);
            if (!entry.choices.includes(value)) entry.choices.push(value);
          }
        }
        continue;
      }
      if (rawType === "textarea") {
        entry.type = "text";
        continue;
      }
      if (rawType === "number") {
        entry.type = "number";
        continue;
      }
      if (!entry.type || entry.type === "string") entry.type = "string";
    }

    return Array.from(byName.values()).map(entry => {
      const field = { key: entry.key, type: entry.type || "string" };
      if (entry.choices.length) field.choices = entry.choices;
      if (entry.secret) field.secret = true;
      return field;
    });
  }

  function controlMatches(control, key) {
    return Boolean(control && control.name === key);
  }

  function collectValues(controls, schema) {
    const list = Array.from(controls || []);
    const fields = schema && Array.isArray(schema) && schema.length
      ? normalizeSchema(schema)
      : schemaFromControls(list);
    const values = Object.create(null);

    for (const field of fields) {
      if (isSecretField(field)) continue;
      const matches = list.filter(control => controlMatches(control, field.key));
      if (!matches.length) continue;

      if (field.type === "bool" || field.type === "checkbox") {
        values[field.key] = matches[0].checked === true;
      } else if (field.type === "radio") {
        const checked = matches.find(control => control.checked === true);
        if (checked && checked.value !== undefined && checked.value !== null) {
          values[field.key] = String(checked.value);
        }
      } else if (field.type === "enum" || field.type === "select") {
        const select = matches.find(control =>
          String(control.type || "").startsWith("select") || Array.isArray(control.options));
        const source = select || matches[0];
        if (source && source.value !== undefined && source.value !== null) {
          values[field.key] = String(source.value);
        }
      } else {
        const source = matches[0];
        if (source && source.value !== undefined && source.value !== null) {
          values[field.key] = String(source.value);
        }
      }
    }

    return sanitizeValues(values, fields).values;
  }

  function applyValues(controls, values, schema) {
    const list = Array.from(controls || []);
    const fields = normalizeSchema(schema);
    const clean = sanitizeValues(values, fields).values;

    for (const field of fields) {
      if (isSecretField(field) || !hasOwn(clean, field.key)) continue;
      const matches = list.filter(control => controlMatches(control, field.key));
      if (!matches.length) continue;
      const value = clean[field.key];

      if (field.type === "bool" || field.type === "checkbox") {
        for (const control of matches) control.checked = value === true;
      } else if (field.type === "radio") {
        for (const control of matches) {
          control.checked = String(control.value) === String(value);
        }
      } else if (field.type === "enum" || field.type === "select") {
        const select = matches.find(control =>
          String(control.type || "").startsWith("select") || Array.isArray(control.options));
        if (select) select.value = String(value);
      } else {
        for (const control of matches) {
          if (String(control.type || "") === "checkbox") control.checked = value === true;
          else control.value = String(value);
        }
      }
    }
    return clean;
  }

  function createMemoryStorage(initial) {
    const map = new Map();
    if (isPlainObject(initial)) {
      for (const [key, value] of Object.entries(initial)) map.set(key, String(value));
    }
    return {
      getItem(key) { return map.has(key) ? map.get(key) : null; },
      setItem(key, value) { map.set(key, String(value)); },
      removeItem(key) { map.delete(key); },
      clear() { map.clear(); },
      _map: map,
    };
  }

  function createSafeStorage(backend) {
    const available = Boolean(backend && typeof backend.getItem === "function" &&
      typeof backend.setItem === "function" && typeof backend.removeItem === "function");
    return {
      available,
      getItem(key) {
        try {
          return available ? backend.getItem(key) : null;
        } catch {
          return null;
        }
      },
      setItem(key, value) {
        try {
          if (available) backend.setItem(key, value);
          return true;
        } catch {
          return false;
        }
      },
      removeItem(key) {
        try {
          if (available) backend.removeItem(key);
        } catch {
          // 存储不可用时静默降级为当前页面内草稿，不影响工具运行。
        }
      },
    };
  }

  function createDraftStore(storage, options) {
    const backend = createSafeStorage(storage);
    const key = options && typeof options.key === "string" && options.key
      ? options.key
      : STORAGE_KEY;

    function readRoot() {
      const raw = backend.getItem(key);
      if (typeof raw !== "string" || !raw) return emptyRoot();
      let parsed;
      try {
        parsed = JSON.parse(raw);
      } catch {
        return emptyRoot();
      }
      if (!isPlainObject(parsed) || parsed.version !== SCHEMA_VERSION ||
          !isPlainObject(parsed.tools)) {
        return emptyRoot();
      }
      return { version: SCHEMA_VERSION, tools: parsed.tools };
    }

    function writeRoot(root) {
      return backend.setItem(key, JSON.stringify({
        version: SCHEMA_VERSION,
        tools: root.tools,
      }));
    }

    function scrubSensitiveValue(value) {
      if (Array.isArray(value)) {
        for (const item of value) scrubSensitiveValue(item);
        return;
      }
      if (!isPlainObject(value)) return;
      for (const key of Object.keys(value)) {
        if (isSensitiveKey(key)) delete value[key];
        else scrubSensitiveValue(value[key]);
      }
    }

    function scrubSensitiveKeys(root) {
      for (const toolId of Object.keys(root.tools)) {
        const bucket = root.tools[toolId];
        if (!isPlainObject(bucket) || !isPlainObject(bucket.values)) {
          delete root.tools[toolId];
          continue;
        }
        scrubSensitiveValue(bucket.values);
      }
    }

    function saveTool(toolId, values, schema) {
      if (!isValidToolId(toolId)) return null;
      const clean = sanitizeValues(values, schema).values;
      const root = readRoot();
      scrubSensitiveKeys(root);
      root.tools[toolId] = { values: clean };
      writeRoot(root);
      return clean;
    }

    function loadTool(toolId, schema) {
      if (!isValidToolId(toolId)) {
        return { values: Object.create(null), existed: false, changed: false, dropped: [] };
      }
      const root = readRoot();
      const bucket = root.tools[toolId];
      if (!isPlainObject(bucket) || !isPlainObject(bucket.values)) {
        return { values: Object.create(null), existed: false, changed: false, dropped: [] };
      }
      const result = sanitizeValues(bucket.values, schema);
      return {
        values: result.values,
        dropped: result.dropped,
        existed: true,
        changed: result.dropped.length > 0,
      };
    }

    function pruneTool(toolId, schema) {
      const loaded = loadTool(toolId, schema);
      if (loaded.existed && loaded.changed) {
        return saveTool(toolId, loaded.values, schema);
      }
      return loaded.values;
    }

    function clearTool(toolId) {
      if (!isValidToolId(toolId)) return false;
      const root = readRoot();
      if (!hasOwn(root.tools, toolId)) return true;
      delete root.tools[toolId];
      if (Object.keys(root.tools).length === 0) backend.removeItem(key);
      else writeRoot(root);
      return true;
    }

    function clearAll() {
      backend.removeItem(key);
    }

    function listToolIds() {
      return Object.keys(readRoot().tools);
    }

    return {
      key,
      saveTool,
      loadTool,
      pruneTool,
      clearTool,
      clearAll,
      listToolIds,
      readRoot,
    };
  }

  function createBrowserStore() {
    const browserStorage = typeof globalThis !== "undefined" ? globalThis.sessionStorage : null;
    return createDraftStore(browserStorage);
  }

  function debounce(fn, wait, options) {
    const delay = Number.isFinite(wait) ? wait : DEFAULT_DEBOUNCE_MS;
    const opts = options || {};
    const setTimeoutImpl = opts.setTimeout ||
      (typeof setTimeout === "function" ? setTimeout : null);
    const clearTimeoutImpl = opts.clearTimeout ||
      (typeof clearTimeout === "function" ? clearTimeout : null);
    let timer = null;

    function debounced(...args) {
      if (timer !== null && clearTimeoutImpl) clearTimeoutImpl(timer);
      if (!setTimeoutImpl) {
        timer = null;
        fn(...args);
        return;
      }
      timer = setTimeoutImpl(() => {
        timer = null;
        fn(...args);
      }, delay);
    }

    debounced.flush = function flush(...args) {
      if (timer !== null) {
        if (clearTimeoutImpl) clearTimeoutImpl(timer);
        timer = null;
        fn(...args);
      }
    };
    debounced.cancel = function cancel() {
      if (timer !== null && clearTimeoutImpl) clearTimeoutImpl(timer);
      timer = null;
    };
    debounced.pending = function pending() {
      return timer !== null;
    };
    return debounced;
  }

  return {
    STORAGE_KEY,
    SCHEMA_VERSION,
    DEFAULT_DEBOUNCE_MS,
    SENSITIVE_KEY_PATTERN,
    isSensitiveKey,
    isSecretField,
    isValidToolId,
    normalizeSchema,
    sanitizeValues,
    schemaFromControls,
    collectValues,
    applyValues,
    createMemoryStorage,
    createSafeStorage,
    createDraftStore,
    createBrowserStore,
    debounce,
  };
});
