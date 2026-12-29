//! 构建期注入 rustc 版本与 target triple，供 `--version` 输出。
use std::process::Command;

fn main() {
    let rustc = std::env::var("RUSTC").unwrap_or_else(|_| "rustc".to_string());
    let raw = Command::new(rustc)
        .arg("--version")
        .output()
        .map(|output| String::from_utf8_lossy(&output.stdout).trim().to_string())
        .unwrap_or_else(|_| "unknown".to_string());
    // `rustc 1.101.0 (hash date)` → 只保留 `1.101.0`，避免版本行重复前缀。
    let version = raw.split_whitespace().nth(1).unwrap_or("unknown").to_string();
    // 版本串含空格，rustc-env 原样保留即可。
    println!("cargo:rustc-env=RUSTC_VERSION={version}");
    let target = std::env::var("TARGET").unwrap_or_else(|_| "unknown".to_string());
    println!("cargo:rustc-env=TARGET_TRIPLE={target}");
    println!("cargo:rerun-if-changed=build.rs");
}
