import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const {
  validateFileName,
  splitArgs,
  buildArtifactUrl,
  formatBytes,
  normalizeKind,
  classifyLogLine,
  clampInt,
} = require("../../toolbox/web/static/builder.js");

test("validateFileName accepts safe relative paths and normalizes slashes", () => {
  assert.deepEqual(validateFileName("src/a.cpp"), { ok: true, name: "src/a.cpp" });
  assert.deepEqual(validateFileName("src\\sub\\b.h"), { ok: true, name: "src/sub/b.h" });
  assert.deepEqual(validateFileName("main.py"), { ok: true, name: "main.py" });
  assert.deepEqual(validateFileName("  dir/x.cpp  "), { ok: true, name: "dir/x.cpp" });
});

test("validateFileName rejects traversal, absolute paths and empty segments", () => {
  for (const bad of ["", "   ", "../x.cpp", "a/../../b.cpp", "a/./b.cpp",
    "/etc/x", "C:/x.cpp", "D:\\x.cpp", "a//b.cpp"]) {
    const result = validateFileName(bad);
    assert.equal(result.ok, false, bad);
  }
});

test("validateFileName rejects reserved names, makefile and binary artifacts", () => {
  for (const [name, reason] of [
    ["CON.cpp", "reserved"],
    ["nul", "reserved"],
    ["com1.txt", "reserved"],
    ["Makefile", "reserved"],
    ["src/Makefile", "reserved"],
    ["a.exe", "forbidden"],
    ["x.pyc", "forbidden"],
    ["__pycache__/m.pyc", "forbidden"],
    ["a|b.cpp", "invalid"],
    ["a:b.cpp", "invalid"],
  ]) {
    const result = validateFileName(name);
    assert.equal(result.ok, false, name);
    assert.equal(result.reason, reason, `${name} -> ${result.reason}`);
  }
  assert.equal(validateFileName(null).ok, false);
});

test("splitArgs handles quotes and Windows backslashes literally", () => {
  assert.deepEqual(splitArgs("a b c"), ["a", "b", "c"]);
  assert.deepEqual(splitArgs('"a b" c'), ["a b", "c"]);
  assert.deepEqual(splitArgs("'x y' z"), ["x y", "z"]);
  assert.deepEqual(splitArgs("D:\\tools\\f.exe --flag=1"),
    ["D:\\tools\\f.exe", "--flag=1"]);
  assert.deepEqual(splitArgs("   "), []);
  assert.deepEqual(splitArgs(""), []);
});

test("buildArtifactUrl percent-encodes name", () => {
  assert.equal(
    buildArtifactUrl("sid123", "my app.exe"),
    "/api/builder/artifact/sid123/my%20app.exe",
  );
  assert.equal(
    buildArtifactUrl("sid123", "a+b.zip"),
    "/api/builder/artifact/sid123/a%2Bb.zip",
  );
});

test("formatBytes scales units and rejects invalid input", () => {
  assert.equal(formatBytes(0), "0 B");
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(1024), "1.0 KiB");
  assert.equal(formatBytes(1536), "1.5 KiB");
  assert.equal(formatBytes(1024 * 1024), "1.0 MiB");
  assert.equal(formatBytes(1024 * 1024 * 1024), "1.0 GiB");
  assert.equal(formatBytes(-1), "-");
  assert.equal(formatBytes(NaN), "-");
  assert.equal(formatBytes(undefined), "-");
});

test("normalizeKind defaults unknown to cpp", () => {
  assert.equal(normalizeKind("python"), "python");
  assert.equal(normalizeKind("cpp"), "cpp");
  assert.equal(normalizeKind("ruby"), "cpp");
  assert.equal(normalizeKind(undefined), "cpp");
});

test("classifyLogLine maps diagnostics to levels", () => {
  assert.equal(classifyLogLine("error: something broke"), "error");
  assert.equal(classifyLogLine("fatal error: missing"), "error");
  assert.equal(classifyLogLine("Traceback (most recent call last):"), "error");
  assert.equal(classifyLogLine("中文错误：失败"), "error");
  assert.equal(classifyLogLine("warning: unused variable"), "warn");
  assert.equal(classifyLogLine("警告：未使用"), "warn");
  assert.equal(classifyLogLine("compiling main.cpp"), "info");
  assert.equal(classifyLogLine(""), "info");
});

test("clampInt clamps and falls back on garbage", () => {
  assert.equal(clampInt("5", 1, 10, 3), 5);
  assert.equal(clampInt("99", 1, 10, 3), 10);
  assert.equal(clampInt("-2", 1, 10, 3), 1);
  assert.equal(clampInt("abc", 1, 10, 3), 3);
  assert.equal(clampInt(undefined, 1, 10, 7), 7);
  assert.equal(clampInt(4.9, 1, 10, 3), 4);
});
