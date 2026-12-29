import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { parseLossless, stringifyLossless } = require("../../toolbox/web/static/jsonloss.js");

test("safe integers stay numbers", () => {
  assert.equal(typeof parseLossless("0"), "number");
  assert.equal(parseLossless("0"), 0);
  assert.equal(parseLossless("-0"), 0);
  assert.equal(parseLossless("42"), 42);
  assert.equal(parseLossless("9007199254740991"), Number.MAX_SAFE_INTEGER);
  assert.equal(parseLossless("-9007199254740991"), Number.MIN_SAFE_INTEGER);
});

test("i64 limits and 1000-digit integers round-trip verbatim", () => {
  const max = "9223372036854775807";
  const min = "-9223372036854775808";
  for (const token of [max, min]) {
    const value = parseLossless(token);
    assert.equal(typeof value, "bigint");
    assert.equal(stringifyLossless(value), token);
  }
  const huge = "1" + "0".repeat(999);
  const parsed = parseLossless(huge);
  assert.equal(typeof parsed, "bigint");
  assert.equal(stringifyLossless(parsed), huge);

  const nested = parseLossless(`{"a":[${max},${min}],"b":{"c":${huge}}}`);
  assert.equal(stringifyLossless(nested), `{\n  "a": [\n    ${max},\n    ${min}\n  ],\n  "b": {\n    "c": ${huge}\n  }\n}`);
});

test("numbers inside strings stay strings", () => {
  const text = '{"id":"9223372036854775807","code":"-9223372036854775808"}';
  const parsed = parseLossless(text);
  assert.equal(typeof parsed.id, "string");
  assert.equal(parsed.id, "9223372036854775807");
  assert.equal(parsed.code, "-9223372036854775808");
  assert.match(stringifyLossless(parsed), /"id": "9223372036854775807"/);
  assert.match(stringifyLossless(parsed), /"code": "-9223372036854775808"/);
});

test("unicode and emoji survive", () => {
  const parsed = parseLossless('{"zh":"中文","emoji":"😀🚀","esc":"a\\nb\\t\\"c"}');
  assert.deepEqual(parsed, { zh: "中文", emoji: "😀🚀", esc: 'a\nb\t"c' });
  const output = stringifyLossless(parsed);
  assert.match(output, /中文/);
  assert.match(output, /😀🚀/);
  assert.ok(!output.includes("\\u4e2d"));
});

test("floats and exponents remain numbers with double behavior", () => {
  assert.equal(parseLossless("1.5"), 1.5);
  assert.equal(parseLossless("0.1"), 0.1);
  assert.equal(parseLossless("1e3"), 1000);
  assert.equal(parseLossless("-2.5e-2"), -0.025);
  assert.equal(stringifyLossless(parseLossless("1.5")), "1.5");
});

test("invalid JSON throws", () => {
  for (const bad of ["", "{", "}", "[1,]", "{'a':1}", "123abc", "{\"a\":}", "nullx", "[1 2]", "\"unterminated"]) {
    assert.throws(() => parseLossless(bad), Error, bad);
  }
});

test("indentation matches JSON.stringify for ordinary fixtures", () => {
  const fixtures = [
    { a: 1, b: "x", c: true, d: null },
    { nested: { x: [1, 2, { y: "中文" }] }, arr: [] },
    [1, "two", false, null, [3, 4]],
    {},
    [],
    { "k": "line\nwith\ttab" },
  ];
  for (const fixture of fixtures) {
    const text = JSON.stringify(fixture);
    assert.equal(
      stringifyLossless(parseLossless(text), 2),
      JSON.stringify(fixture, null, 2),
    );
  }
});

test("bigint tokens are not quoted", () => {
  const output = stringifyLossless({ big: 9223372036854775807n, small: 1 });
  assert.match(output, /"big": 9223372036854775807/);
  assert.doesNotMatch(output, /"big": "9223372036854775807"/);
});

test("undefined, functions and symbols follow JSON semantics", () => {
  const object = { a: undefined, b: () => 1, c: Symbol("s"), d: 1 };
  assert.equal(stringifyLossless(object), '{\n  "d": 1\n}');
  const array = [undefined, () => 1, Symbol("s"), 1];
  assert.equal(stringifyLossless(array), "[\n  null,\n  null,\n  null,\n  1\n]");
  assert.equal(stringifyLossless(undefined), undefined);
});

test("compact indent=0 output", () => {
  assert.equal(stringifyLossless({ a: [1, 2] }, 0), '{"a":[1,2]}');
});

test("__proto__ key does not pollute prototype", () => {
  const parsed = parseLossless('{"__proto__":{"polluted":true},"ok":1}');
  assert.equal(Object.prototype.polluted, undefined);
  assert.equal(parsed.ok, 1);
  assert.equal(parsed.__proto__.polluted, true);
  delete Object.prototype.polluted;
});

test("non-finite number tokens throw SyntaxError instead of Infinity", () => {
  // 服务端 allow_nan=False 不会下发这类 token；此处锁定库自身健壮性（F-N9）。
  for (const token of ["1e400", "1e309", "-1e400", "1E9999"]) {
    assert.throws(() => parseLossless(token), SyntaxError, token);
  }
  // 普通有限指数仍正常解析。
  assert.equal(parseLossless("1e3"), 1000);
});

test("object toJSON returning undefined serializes the value as null", () => {
  // 与数组路径的 undefined → null 兜底保持一致，避免拼出非法的 "key":undefined。
  const output = stringifyLossless({ a: { toJSON: () => undefined } });
  assert.equal(output, '{\n  "a": null\n}');
  assert.equal(stringifyLossless({ a: { toJSON: () => undefined } }, 0), '{"a":null}');
});
