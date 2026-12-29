/*!
 * ToolboxJSON —— 无损 JSON 解析与序列化（零依赖，普通脚本）。
 *
 * 背景：浏览器原生 JSON.parse 会把超出 Number.MAX_SAFE_INTEGER 的整数
 * 转成 double，导致栈式虚拟机 i64、mini-Lisp 大整数等结果丢精度。
 * 本模块把超范围的整数 token 解析为 BigInt，序列化时原样输出整数 token。
 * 小数、指数和字符串内的数字仍按标准 JSON 语义处理。
 *
 * 适用边界：仅保证服务端合法 JSON（无 NaN/Infinity）的无损往返；
 * 遇到 Number(token) 非有限的数字（如 1e400、1e309）会抛 SyntaxError，
 * 不会把 Infinity/-Infinity 写入结果。
 */
(function (root, factory) {
  "use strict";
  const api = factory();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.ToolboxJSON = api;
  else if (typeof globalThis !== "undefined") globalThis.ToolboxJSON = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  const MAX_SAFE = BigInt(Number.MAX_SAFE_INTEGER);
  const MIN_SAFE = BigInt(Number.MIN_SAFE_INTEGER);
  const WHITESPACE = " \t\n\r";
  const DIGITS = "0123456789";

  function parseLossless(text) {
    if (typeof text !== "string") {
      throw new Error("parseLossless: input must be a string");
    }
    const source = text;
    const length = source.length;
    let index = 0;

    function fail(message) {
      throw new Error("Invalid JSON at position " + index + ": " + message);
    }

    function skipWhitespace() {
      while (index < length && WHITESPACE.indexOf(source[index]) !== -1) index++;
    }

    function peek() {
      return source[index];
    }

    function parseString() {
      // 当前字符是开头的双引号。
      index++;
      let output = "";
      while (index < length) {
        const char = source[index++];
        if (char === '"') return output;
        if (char === "\\") {
          const escape = source[index++];
          switch (escape) {
            case '"': output += '"'; break;
            case "\\": output += "\\"; break;
            case "/": output += "/"; break;
            case "b": output += "\b"; break;
            case "f": output += "\f"; break;
            case "n": output += "\n"; break;
            case "r": output += "\r"; break;
            case "t": output += "\t"; break;
            case "u": {
              const hex = source.slice(index, index + 4);
              if (!/^[0-9a-fA-F]{4}$/.test(hex)) fail("invalid unicode escape");
              index += 4;
              let code = parseInt(hex, 16);
              // 合并 UTF-16 代理对。
              if (
                code >= 0xd800 && code <= 0xdbff &&
                source[index] === "\\" && source[index + 1] === "u"
              ) {
                const lowHex = source.slice(index + 2, index + 6);
                if (/^[0-9a-fA-F]{4}$/.test(lowHex)) {
                  const low = parseInt(lowHex, 16);
                  if (low >= 0xdc00 && low <= 0xdfff) {
                    code = 0x10000 + ((code - 0xd800) << 10) + (low - 0xdc00);
                    index += 6;
                  }
                }
              }
              output += String.fromCodePoint(code);
              break;
            }
            default:
              fail("invalid escape \\" + escape);
          }
        } else {
          if (char.charCodeAt(0) < 0x20) fail("unescaped control character in string");
          output += char;
        }
      }
      fail("unterminated string");
    }

    function parseNumber() {
      const start = index;
      let isInteger = true;
      if (source[index] === "-") index++;
      if (source[index] === "0") {
        index++;
      } else if (source[index] >= "1" && source[index] <= "9") {
        while (DIGITS.indexOf(source[index]) !== -1) index++;
      } else {
        fail("invalid number");
      }
      if (source[index] === ".") {
        isInteger = false;
        index++;
        if (DIGITS.indexOf(source[index]) === -1) fail("invalid fraction");
        while (DIGITS.indexOf(source[index]) !== -1) index++;
      }
      if (source[index] === "e" || source[index] === "E") {
        isInteger = false;
        index++;
        if (source[index] === "+" || source[index] === "-") index++;
        if (DIGITS.indexOf(source[index]) === -1) fail("invalid exponent");
        while (DIGITS.indexOf(source[index]) !== -1) index++;
      }
      const token = source.slice(start, index);
      if (isInteger) {
        const value = BigInt(token);
        if (value >= MIN_SAFE && value <= MAX_SAFE) return Number(value);
        return value;
      }
      const numericValue = Number(token);
      // 服务端 allow_nan=False 不会下发 Infinity；此处为库自身健壮性兜底，
      // 拒绝 1e400/1e309 等溢出为 Infinity/-Infinity 的 token。
      if (!Number.isFinite(numericValue)) {
        throw new SyntaxError("Invalid JSON number (non-finite): " + token);
      }
      return numericValue;
    }

    function parseLiteral(literal, value) {
      if (source.startsWith(literal, index)) {
        index += literal.length;
        return value;
      }
      fail("invalid literal");
    }

    function parseArray() {
      const array = [];
      index++; // [
      skipWhitespace();
      if (peek() === "]") {
        index++;
        return array;
      }
      while (index < length) {
        array.push(parseValue());
        skipWhitespace();
        const char = source[index];
        if (char === ",") {
          index++;
          skipWhitespace();
          continue;
        }
        if (char === "]") {
          index++;
          return array;
        }
        fail("expected ',' or ']'");
      }
      fail("unterminated array");
    }

    function parseObject() {
      const object = {};
      index++; // {
      skipWhitespace();
      if (peek() === "}") {
        index++;
        return object;
      }
      while (index < length) {
        skipWhitespace();
        if (peek() !== '"') fail("expected a string key");
        const key = parseString();
        skipWhitespace();
        if (source[index] !== ":") fail("expected ':'");
        index++;
        const value = parseValue();
        // defineProperty 避免 "__proto__" 键触发原型 setter，行为对齐 JSON.parse。
        Object.defineProperty(object, key, {
          value,
          writable: true,
          enumerable: true,
          configurable: true,
        });
        skipWhitespace();
        const char = source[index];
        if (char === ",") {
          index++;
          continue;
        }
        if (char === "}") {
          index++;
          return object;
        }
        fail("expected ',' or '}'");
      }
      fail("unterminated object");
    }

    function parseValue() {
      skipWhitespace();
      const char = peek();
      if (char === "{") return parseObject();
      if (char === "[") return parseArray();
      if (char === '"') return parseString();
      if (char === "t") return parseLiteral("true", true);
      if (char === "f") return parseLiteral("false", false);
      if (char === "n") return parseLiteral("null", null);
      if (char === "-" || (char >= "0" && char <= "9")) return parseNumber();
      fail("unexpected character " + JSON.stringify(char));
    }

    const result = parseValue();
    skipWhitespace();
    if (index !== length) fail("unexpected trailing content");
    return result;
  }

  function stringifyLossless(value, indent) {
    let indentText;
    if (typeof indent === "number") indentText = " ".repeat(Math.max(0, indent));
    else if (typeof indent === "string") indentText = indent;
    else indentText = "  ";
    const pretty = indentText.length > 0;
    const seen = new WeakSet();

    function serialize(current, depth) {
      if (current === null) return "null";
      const type = typeof current;
      if (type === "bigint") return current.toString();
      if (type === "number") return JSON.stringify(current);
      if (type === "boolean") return current ? "true" : "false";
      if (type === "string") return JSON.stringify(current);
      if (type === "undefined" || type === "function" || type === "symbol") return undefined;
      if (type === "object") {
        if (typeof current.toJSON === "function") {
          return serialize(current.toJSON(), depth);
        }
        if (seen.has(current)) {
          throw new TypeError("Converting circular structure to JSON");
        }
        seen.add(current);
        try {
          if (Array.isArray(current)) {
            if (current.length === 0) return "[]";
            const items = current.map((item) => {
              const rendered = serialize(item, depth + 1);
              return rendered === undefined ? "null" : rendered;
            });
            if (!pretty) return "[" + items.join(",") + "]";
            const pad = indentText.repeat(depth + 1);
            const close = indentText.repeat(depth);
            return "[\n" + items.map((item) => pad + item).join(",\n") + "\n" + close + "]";
          }
          const keys = Object.keys(current).filter((key) => {
            const item = current[key];
            return item !== undefined && typeof item !== "function" && typeof item !== "symbol";
          });
          if (keys.length === 0) return "{}";
          const entries = keys.map((key) => {
            const rendered = serialize(current[key], depth + 1);
            // 与数组路径一致：toJSON() 返回 undefined 等边界下输出 null，
            // 避免拼出非法的 “"key":undefined”。
            const valueText = rendered === undefined ? "null" : rendered;
            return JSON.stringify(key) + (pretty ? ": " : ":") + valueText;
          });
          if (!pretty) return "{" + entries.join(",") + "}";
          const pad = indentText.repeat(depth + 1);
          const close = indentText.repeat(depth);
          return "{\n" + entries.map((entry) => pad + entry).join(",\n") + "\n" + close + "}";
        } finally {
          seen.delete(current);
        }
      }
      // 未知类型按 JSON.stringify 语义处理。
      return undefined;
    }

    return serialize(value, 0);
  }

  return { parseLossless, stringifyLossless };
});
