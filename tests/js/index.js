"use strict";

/*
 * 兼容垫片：部分 Node 22 版本对 `node --test tests/js` 这种显式目录参数
 * 按 CommonJS 入口解析（寻找 index.js），而不是做目录测试发现。
 * 这里动态导入同目录的 *.test.mjs，使该命令在各 Node 22 小版本上都能运行。
 * 支持目录发现的新版本会按默认模式只收集 *.test.mjs，本文件不会被当作测试文件。
 */
Promise.all([
  import("./jsonloss.test.mjs"),
  import("./app_filter.test.mjs"),
  import("./app_profiles.test.mjs"),
  import("./secret_clear.test.mjs"),
  import("./draft_store.test.mjs"),
  import("./builder_state.test.mjs"),
]).catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
