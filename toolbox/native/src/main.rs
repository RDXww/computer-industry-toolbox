//! toolbox-native：工具箱可选的 JSON Lines 单二进制 sidecar（std-only）。
//!
//! 协议（每行一个 JSON 请求/响应，详见 docs/RUST_PLAN.md §4）：
//! - 请求：`{"id":"<str>","tool":"<tool_id>","params":{...}}`
//! - 成功：`{"id":"...","ok":true,"data":<与 Python 同构>}`
//! - 失败：`{"id":"...","ok":false,"error":{"code","field"?,"details"?}}`
//!
//! 安全/健壮性：不做网络监听、不读环境变量中的 secret、不写文件；
//! stdout 只写协议行，诊断走 stderr 且不含 params；单请求 panic 被捕获为
//! internal_error 响应，不杀进程；请求行有 16 MiB 上限。

mod diff;
mod json;
mod text;
mod vm;

use std::io::{self, BufRead, BufWriter, Read, Write};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::process::ExitCode;

use json::Value;

const MAX_LINE_BYTES: usize = 16 * 1024 * 1024;

pub struct SidecarError {
    pub code: String,
    pub field: Option<String>,
    pub details: Vec<(String, Value)>,
}

impl SidecarError {
    pub fn new(code: &str, field: Option<String>) -> Self {
        Self {
            code: code.to_string(),
            field,
            details: Vec::new(),
        }
    }
}

fn ok_response(id: Value, data: Value) -> Value {
    Value::object(vec![
        ("id".to_string(), id),
        ("ok".to_string(), Value::Bool(true)),
        ("data".to_string(), data),
    ])
}

fn error_response(id: Value, error: &SidecarError) -> Value {
    let mut error_fields = vec![("code".to_string(), Value::string(error.code.clone()))];
    if let Some(field) = &error.field {
        error_fields.push(("field".to_string(), Value::string(field.clone())));
    }
    if !error.details.is_empty() {
        error_fields.push(("details".to_string(), Value::Object(error.details.clone())));
    }
    Value::object(vec![
        ("id".to_string(), id),
        ("ok".to_string(), Value::Bool(false)),
        ("error".to_string(), Value::object(error_fields)),
    ])
}

fn protocol_error(id: Value, code: &str) -> Value {
    error_response(id, &SidecarError::new(code, None))
}

/// 处理一个已解析的请求对象；任何业务错误都以结构化响应返回，不 panic。
fn handle_request(request: &Value) -> Value {
    let id = request
        .get("id")
        .and_then(Value::as_str)
        .map(|value| Value::string(value.to_string()))
        .unwrap_or(Value::Null);

    let tool = match request.get("tool").and_then(Value::as_str) {
        Some(tool) => tool,
        None => return protocol_error(Value::Null, "invalid_request"),
    };
    let params = request.get("params").cloned().unwrap_or(Value::Object(Vec::new()));
    let params_object = params.as_object().cloned().unwrap_or_default();
    let params_value = Value::Object(params_object);

    let outcome = match tool {
        "text.diff" => diff::run(&params_value),
        "text.stats" => text::run_stats(&params_value),
        "text.frequency" => text::run_frequency(&params_value),
        "interpreter.stack_vm" => vm::run(&params_value),
        _ => Err(SidecarError::new("unknown_tool", None)),
    };

    match outcome {
        Ok(data) => ok_response(id, data),
        Err(error) => error_response(id, &error),
    }
}

/// 解析单行并生成响应；坏 JSON/缺字段统一 id:null 的 invalid_request。
fn handle_line(line: &str) -> Value {
    match json::parse(line) {
        Ok(Value::Object(items)) => {
            let request = Value::Object(items);
            // 缺 id 时 handle_request 会回 null；缺 tool/params 走 invalid_request。
            handle_request(&request)
        }
        Ok(_) => protocol_error(Value::Null, "invalid_request"),
        Err(_) => protocol_error(Value::Null, "invalid_request"),
    }
}

enum LineOutcome {
    Line(String),
    TooLarge,
    Eof,
}

/// 有界按行读取：超过 MAX_LINE_BYTES 时丢弃该行剩余字节并返回 TooLarge，
/// 避免单个超大请求造成无界内存放大。
///
/// 基于 [`BufReader`] 的内部缓冲，正确处理「一次 read 拿到多行」的情况：
/// 只消费到当前行的换行符，换行之后的字节保留在 BufReader 中供下一行读取，
/// 绝不能随当前行一起丢弃（否则流水线/合并写入的后续请求会丢失并使对端阻塞）。
struct BoundedLineReader<R: Read> {
    inner: std::io::BufReader<R>,
}

impl<R: Read> BoundedLineReader<R> {
    fn new(inner: R) -> Self {
        Self {
            inner: std::io::BufReader::with_capacity(8192, inner),
        }
    }

    fn decode(line: &[u8]) -> LineOutcome {
        // 非法 UTF-8 不杀进程：退化为空行，交由 JSON 解析返回 invalid_request。
        match std::str::from_utf8(line) {
            Ok(text) => LineOutcome::Line(text.to_string()),
            Err(_) => LineOutcome::Line(String::new()),
        }
    }

    fn next_line(&mut self) -> LineOutcome {
        let mut line: Vec<u8> = Vec::with_capacity(8192);
        let mut dropping = false;

        loop {
            let available = match self.inner.fill_buf() {
                Ok(buffer) if !buffer.is_empty() => buffer,
                Ok(_) => {
                    // EOF：最后一行可能没有结尾换行。
                    if dropping {
                        return LineOutcome::TooLarge;
                    }
                    if line.is_empty() {
                        return LineOutcome::Eof;
                    }
                    return Self::decode(&line);
                }
                Err(_) => return LineOutcome::Eof,
            };

            let newline_at = available.iter().position(|byte| *byte == b'\n');
            let payload_len = newline_at.unwrap_or(available.len());
            let consume_len = payload_len + usize::from(newline_at.is_some());

            if !dropping {
                if line.len() + payload_len > MAX_LINE_BYTES {
                    // 本行超限：清空已累积内容，继续消费并丢弃到换行符。
                    dropping = true;
                    line.clear();
                } else {
                    line.extend_from_slice(&available[..payload_len]);
                }
            }

            // `available` 的最后一次使用已在上面的 extend/position 完成，
            // NLL 会在此前结束借用，随后即可可变调用 consume 推进缓冲。
            self.inner.consume(consume_len);

            if newline_at.is_some() {
                return if dropping {
                    LineOutcome::TooLarge
                } else {
                    Self::decode(&line)
                };
            }
            // 本块没有换行：继续 fill_buf 读取后续块（含跨行的 UTF-8 字节）。
        }
    }
}

fn print_version() {
    println!(
        "toolbox-native {} rustc {} target {}",
        env!("CARGO_PKG_VERSION"),
        env!("RUSTC_VERSION"),
        env!("TARGET_TRIPLE"),
    );
}

fn print_help() {
    println!("toolbox-native {} — JSON Lines sidecar for the IT Toolbox", env!("CARGO_PKG_VERSION"));
    println!("usage: toolbox-native [--version|--help]");
    println!("with no arguments it serves JSON Lines requests on stdin/stdout.");
}

fn run_server() -> ExitCode {
    let stdin = io::stdin();
    let mut reader = BoundedLineReader::new(stdin.lock());
    let stdout = io::stdout();
    let mut writer = BufWriter::new(stdout.lock());

    loop {
        match reader.next_line() {
            LineOutcome::Eof => break,
            LineOutcome::TooLarge => {
                let response = protocol_error(Value::Null, "request_too_large");
                if writeln!(writer, "{}", json::to_string(&response)).is_err() {
                    return ExitCode::FAILURE;
                }
                let _ = writer.flush();
            }
            LineOutcome::Line(line) => {
                let response = catch_unwind(AssertUnwindSafe(|| handle_line(&line)))
                    .unwrap_or_else(|_| protocol_error(Value::Null, "internal_error"));
                if writeln!(writer, "{}", json::to_string(&response)).is_err() {
                    return ExitCode::FAILURE;
                }
                if writer.flush().is_err() {
                    return ExitCode::FAILURE;
                }
            }
        }
    }
    ExitCode::SUCCESS
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().collect();
    if let Some(flag) = args.get(1) {
        match flag.as_str() {
            "--version" | "-V" => {
                print_version();
                return ExitCode::SUCCESS;
            }
            "--help" | "-h" => {
                print_help();
                return ExitCode::SUCCESS;
            }
            other => {
                eprintln!("[native] unknown argument: {other}");
                print_help();
                return ExitCode::from(2);
            }
        }
    }
    run_server()
}
