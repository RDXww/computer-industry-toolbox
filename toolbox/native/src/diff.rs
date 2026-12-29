//! `text.diff` 的 Rust 等价实现。
//!
//! 逐行移植 `toolbox/tools/text/diff.py`：Python `str.splitlines()` 语义
//! （含 VT/FF/FS/GS/RS/NEL/LS/PS 边界与 CRLF 合一）、滚动 DP LCS、
//! Hirschberg 分治、以及基于 `list.index(line, start)` 的重构顺序。
//! 目标是与 Python 权威实现逐值一致（含重复行对齐与 op 顺序）。

use std::collections::VecDeque;

use crate::json::Value;
use crate::SidecarError;

/// 等价于 Python `str.splitlines()`：CRLF 视为一个边界，结尾边界不产生空串，
/// 并识别 VT/FF/FS/GS/RS/NEL/LS/PS 等 Unicode 行边界。
pub(crate) fn splitlines_py(s: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut current = String::new();
    let mut chars = s.chars().peekable();
    while let Some(ch) = chars.next() {
        match ch {
            '\n' => out.push(std::mem::take(&mut current)),
            '\r' => {
                if matches!(chars.peek(), Some('\n')) {
                    chars.next();
                }
                out.push(std::mem::take(&mut current));
            }
            '\u{000B}' | '\u{000C}' | '\u{001C}' | '\u{001D}' | '\u{001E}'
            | '\u{0085}' | '\u{2028}' | '\u{2029}' => {
                out.push(std::mem::take(&mut current));
            }
            other => current.push(other),
        }
    }
    // 仅当最后一个边界之后仍有字符时补尾部；结尾边界已在上面 push 过（可能是空串）。
    if !current.is_empty() {
        out.push(current);
    }
    out
}

fn lcs_lengths(old: &[String], new: &[String]) -> Vec<usize> {
    let mut previous = vec![0usize; new.len() + 1];
    for old_line in old {
        let mut current = Vec::with_capacity(new.len() + 1);
        current.push(0);
        for (column, new_line) in new.iter().enumerate() {
            let value = if old_line == new_line {
                previous[column] + 1
            } else {
                previous[column + 1].max(current[column])
            };
            current.push(value);
        }
        previous = current;
    }
    previous
}

fn split_column(old: &[String], new: &[String], middle: usize) -> usize {
    let forward = lcs_lengths(&old[..middle], new);
    let old_reversed: Vec<String> = old[middle..].iter().rev().cloned().collect();
    let new_reversed: Vec<String> = new.iter().rev().cloned().collect();
    let backward = lcs_lengths(&old_reversed, &new_reversed);

    // Python max(range(...), key=...) 在并列时返回第一个最大值，这里用严格 > 保持。
    let mut best_column = 0usize;
    let mut best_value = 0usize;
    for column in 0..=new.len() {
        let value = forward[column] + backward[new.len() - column];
        if value > best_value {
            best_value = value;
            best_column = column;
        }
    }
    best_column
}

enum Task {
    Segment(Vec<String>, Vec<String>),
    /// 已确认相等、可直接按序追加的公共后缀行。
    Literal(Vec<String>),
}

/// Hirschberg 风格 LCS，返回按序的公共行。
///
/// 用显式队列替代递归，避免极端“逐行剥后缀”输入导致 Rust 栈溢出；
/// 队列顺序保证拼接结果与 Python 递归返回完全一致。
fn lcs(old_in: &[String], new_in: &[String]) -> Vec<String> {
    let mut output = Vec::new();
    let mut queue: VecDeque<Task> = VecDeque::new();
    queue.push_back(Task::Segment(old_in.to_vec(), new_in.to_vec()));

    while let Some(task) = queue.pop_front() {
        let (mut old, mut new) = match task {
            Task::Literal(lines) => {
                output.extend(lines);
                continue;
            }
            Task::Segment(old, new) => (old, new),
        };

        if new.len() > old.len() {
            std::mem::swap(&mut old, &mut new);
        }
        if new.is_empty() {
            continue;
        }
        if new.len() == 1 {
            if old.contains(&new[0]) {
                output.push(new[0].clone());
            }
            continue;
        }

        let mut start = 0usize;
        while start < new.len() && old[start] == new[start] {
            start += 1;
        }
        let mut old_end = old.len();
        let mut new_end = new.len();
        while start < new_end && old[old_end - 1] == new[new_end - 1] {
            old_end -= 1;
            new_end -= 1;
        }

        if start > 0 || new_end < new.len() {
            for line in &old[..start] {
                output.push(line.clone());
            }
            let middle_old = old[start..old_end].to_vec();
            let middle_new = new[start..new_end].to_vec();
            let suffix = old[old_end..].to_vec();
            // push_front 顺序：先压后缀再压中段，出队顺序为 中段 → 后缀 → 其余。
            queue.push_front(Task::Literal(suffix));
            queue.push_front(Task::Segment(middle_old, middle_new));
        } else {
            let middle = old.len() / 2;
            let column = split_column(&old, &new, middle);
            let left_old = old[..middle].to_vec();
            let left_new = new[..column].to_vec();
            let right_old = old[middle..].to_vec();
            let right_new = new[column..].to_vec();
            queue.push_front(Task::Segment(right_old, right_new));
            queue.push_front(Task::Segment(left_old, left_new));
        }
    }
    output
}

fn change(op: &str, text: &str) -> Value {
    Value::object(vec![
        ("op".to_string(), Value::string(op)),
        ("text".to_string(), Value::string(text)),
    ])
}

pub fn run(params: &Value) -> Result<Value, SidecarError> {
    let old = params
        .get("old")
        .and_then(Value::as_str)
        .ok_or_else(|| SidecarError::new("invalid_text", None))?;
    let new = params
        .get("new")
        .and_then(Value::as_str)
        .ok_or_else(|| SidecarError::new("invalid_text", None))?;

    let before = splitlines_py(old);
    let after = splitlines_py(new);

    let before_set: std::collections::HashSet<&String> = before.iter().collect();
    let after_set: std::collections::HashSet<&String> = after.iter().collect();
    let shared: std::collections::HashSet<String> = before_set
        .intersection(&after_set)
        .map(|line| (*line).clone())
        .collect();

    let common_old: Vec<String> = before
        .iter()
        .filter(|line| shared.contains(*line))
        .cloned()
        .collect();
    let common_new: Vec<String> = after
        .iter()
        .filter(|line| shared.contains(*line))
        .cloned()
        .collect();
    let common = lcs(&common_old, &common_new);

    let mut changes: Vec<Value> = Vec::new();
    let mut old_start = 0usize;
    let mut new_start = 0usize;

    for line in &common {
        let old_offset = before[old_start..]
            .iter()
            .position(|candidate| candidate == line)
            .expect("common line must exist in before")
            + old_start;
        let new_offset = after[new_start..]
            .iter()
            .position(|candidate| candidate == line)
            .expect("common line must exist in after")
            + new_start;

        for item in &before[old_start..old_offset] {
            changes.push(change("deleted", item));
        }
        for item in &after[new_start..new_offset] {
            changes.push(change("added", item));
        }
        changes.push(change("unchanged", line));
        old_start = old_offset + 1;
        new_start = new_offset + 1;
    }
    for item in &before[old_start..] {
        changes.push(change("deleted", item));
    }
    for item in &after[new_start..] {
        changes.push(change("added", item));
    }

    Ok(Value::Array(changes))
}
