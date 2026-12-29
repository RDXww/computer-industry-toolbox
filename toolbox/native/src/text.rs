//! `text.stats` 与 `text.frequency` 的 Rust 等价实现（std-only）。
//!
//! 口径以 `toolbox/tools/text/stats.py`、`frequency.py`、`_shared.py` 为权威：
//! - 分词正则 `[A-Za-z]+(?:['’][A-Za-z]+)*|[^\x00-\x7f]`，随后过滤：
//!   ASCII 词保留；非 ASCII 候选是单个码点，仅当 Python
//!   `unicodedata.name(ch, "")` 以 `CJK UNIFIED IDEOGRAPH-` /
//!   `CJK COMPATIBILITY IDEOGRAPH-` 开头（即汉字）才保留。
//! - 汉字区间表由本机 Python 3.13（Unicode 15.1.0，3.13.0 与 3.13.16 一致）
//!   全码点枚举 `unicodedata.name` 前缀生成并压缩为 13 段（共 98,682 字），
//!   不使用 Rust 自身较新 Unicode 版本的区间，避免版本漂移。
//! - 保留的非 ASCII 词只有汉字，而汉字 `.lower()` 恒等；ASCII 词只含
//!   A-Za-z 与 `'`(U+0027)/`’`(U+2019)，小写仅涉及 ASCII A-Z。因此这里
//!   只需 ASCII 小写。全码点 spike 结论：Python 的 1433 个非恒等 lower 映射
//!   在 Rust `char::to_lowercase` 中全部一致（含 U+0130 展开为 i + U+0307）；
//!   Rust 多出的 75 个新版 Unicode 映射码点全部是被分词器丢弃的非汉字字符，
//!   Python 侧另有保守能力门控（见 frequency.py）。
//! - 行切分复用 `diff::splitlines_py`（完整 `str.splitlines()` 边界集）。

use std::cmp::Ordering;
use std::collections::HashMap;

use crate::diff::splitlines_py;
use crate::json::Value;
use crate::SidecarError;

/// 精确汉字区间（闭区间，码点），由 Python 3.13 `unicodedata.name` 前缀枚举压缩。
const HAN_RANGES: &[(u32, u32)] = &[
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFA6D),
    (0xFA70, 0xFAD9),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2B739),
    (0x2B740, 0x2B81D),
    (0x2B820, 0x2CEA1),
    (0x2CEB0, 0x2EBE0),
    (0x2EBF0, 0x2EE5D),
    (0x2F800, 0x2FA1D),
    (0x30000, 0x3134A),
    (0x31350, 0x323AF),
];

fn is_han(cp: u32) -> bool {
    HAN_RANGES
        .binary_search_by(|(lo, hi)| {
            if cp < *lo {
                Ordering::Greater
            } else if cp > *hi {
                Ordering::Less
            } else {
                Ordering::Equal
            }
        })
        .is_ok()
}

/// 分词结果：ASCII 词（借用原文切片）或单个汉字码点。
enum Token<'a> {
    Ascii(&'a str),
    Han(char),
}

/// 等价于 `_shared.words()`：按正则候选扫描并应用汉字过滤，逐个回调保留词。
///
/// 扫描为单遍字符遍历，行为与 `re.finditer` + 过滤一致：
/// - ASCII 字母起头时消费 `[A-Za-z]+`，随后反复消费「`'`/`’` + 字母串」；
///   撇号后若不是字母则停止且不消费该撇号（留给下一轮扫描，等价正则回溯）。
/// - 任意非 ASCII 码点匹配第二分支（恰好一个码点），汉字保留，其余丢弃。
/// - ASCII 非字母（数字/标点/空白/控制符）两个分支都不匹配，跳过一码点。
fn for_each_word<'a, F>(text: &'a str, mut emit: F)
where
    F: FnMut(Token<'a>),
{
    let n = text.len();
    let mut i = 0usize;

    while i < n {
        let ch = text[i..].chars().next().expect("valid UTF-8 char");
        let cp = ch as u32;

        if ch.is_ascii_alphabetic() {
            let start = i;
            let mut j = i + ch.len_utf8();

            // 首个 [A-Za-z]+。
            while j < n {
                let c = text[j..].chars().next().expect("valid UTF-8 char");
                if c.is_ascii_alphabetic() {
                    j += c.len_utf8();
                } else {
                    break;
                }
            }

            // (?:['’][A-Za-z]+)*
            loop {
                let apostrophe_len = if text[j..].starts_with('\'') {
                    Some(1usize)
                } else if text[j..].starts_with('\u{2019}') {
                    Some(3usize)
                } else {
                    None
                };
                let Some(alen) = apostrophe_len else { break };

                let next = text.get(j + alen..).and_then(|rest| rest.chars().next());
                match next {
                    Some(c) if c.is_ascii_alphabetic() => {
                        j += alen;
                        while j < n {
                            let c = text[j..].chars().next().expect("valid UTF-8 char");
                            if c.is_ascii_alphabetic() {
                                j += c.len_utf8();
                            } else {
                                break;
                            }
                        }
                    }
                    _ => break,
                }
            }

            emit(Token::Ascii(&text[start..j]));
            i = j;
        } else if cp > 0x7F {
            // 第二分支 [^\x00-\x7f]：恰好一个非 ASCII 码点。
            if is_han(cp) {
                emit(Token::Han(ch));
            }
            i += ch.len_utf8();
        } else {
            i += ch.len_utf8();
        }
    }
}

fn require_text(params: &Value) -> Result<&str, SidecarError> {
    params
        .get("text")
        .and_then(Value::as_str)
        .ok_or_else(|| SidecarError::new("invalid_text", None))
}

fn as_bool(value: Option<&Value>) -> Option<bool> {
    match value {
        Some(Value::Bool(b)) => Some(*b),
        _ => None,
    }
}

fn ascii_lowercase(s: &str) -> String {
    s.chars()
        .map(|c| {
            if c.is_ascii_uppercase() {
                c.to_ascii_lowercase()
            } else {
                c
            }
        })
        .collect()
}

// ---------------------------------------------------------------------------
// text.stats
// ---------------------------------------------------------------------------

pub fn run_stats(params: &Value) -> Result<Value, SidecarError> {
    let text = require_text(params)?;

    let lines = splitlines_py(text);

    let mut chinese_characters = 0usize;
    let mut english_characters = 0usize;
    let mut english_words = 0usize;
    let mut chinese_lines = 0usize;
    let mut english_lines = 0usize;

    for line in &lines {
        let mut has_chinese = false;
        let mut has_english = false;

        // 回调收集本行计数（闭包捕获本行可变计数器）。
        let mut line_chinese = 0usize;
        let mut line_english_chars = 0usize;
        let mut line_english_words = 0usize;
        for_each_word(line, |token| match token {
            Token::Ascii(word) => {
                has_english = true;
                line_english_words += 1;
                // 词内唯一非字母是撇号（' 或 ’），Python isalpha() 均为假；
                // 这里只数 ASCII 字母，与 sum(c.isalpha() ...) 等价。
                line_english_chars += word.chars().filter(|c| c.is_ascii_alphabetic()).count();
            }
            Token::Han(_) => {
                has_chinese = true;
                line_chinese += 1;
            }
        });

        chinese_characters += line_chinese;
        english_characters += line_english_chars;
        english_words += line_english_words;
        if has_chinese {
            chinese_lines += 1;
        }
        if has_english {
            english_lines += 1;
        }
    }

    let characters = text.chars().count();
    let chinese_words = chinese_characters;
    let words = chinese_characters + english_words;

    // 键顺序与 stats.py 的 data 字面量保持一致（dict 相等不看顺序，文本输出更稳）。
    Ok(Value::object(vec![
        ("characters".to_string(), Value::Int(characters as i64)),
        ("words".to_string(), Value::Int(words as i64)),
        ("lines".to_string(), Value::Int(lines.len() as i64)),
        ("chinese_characters".to_string(), Value::Int(chinese_characters as i64)),
        ("chinese_words".to_string(), Value::Int(chinese_words as i64)),
        ("chinese_lines".to_string(), Value::Int(chinese_lines as i64)),
        ("english_characters".to_string(), Value::Int(english_characters as i64)),
        ("english_words".to_string(), Value::Int(english_words as i64)),
        ("english_lines".to_string(), Value::Int(english_lines as i64)),
    ]))
}

// ---------------------------------------------------------------------------
// text.frequency
// ---------------------------------------------------------------------------

pub fn run_frequency(params: &Value) -> Result<Value, SidecarError> {
    let text = require_text(params)?;
    // Python 绑定层保证 case_sensitive 为 bool；防御性默认 false（与工具默认一致）。
    let case_sensitive = as_bool(params.get("case_sensitive")).unwrap_or(false);

    let mut first_order: Vec<String> = Vec::new();
    let mut counts: HashMap<String, usize> = HashMap::new();

    for_each_word(text, |token| {
        let key = match token {
            Token::Ascii(word) => {
                if case_sensitive {
                    word.to_string()
                } else {
                    ascii_lowercase(word)
                }
            }
            // 汉字单字成词；Python str.lower() 对汉字恒等，大小写模式都原样。
            Token::Han(ch) => ch.to_string(),
        };

        match counts.get_mut(&key) {
            Some(count) => *count += 1,
            None => {
                counts.insert(key.clone(), 1);
                first_order.push(key);
            }
        }
    });

    // Counter.most_common()：计数降序，平局保持首次插入顺序（稳定排序）。
    let mut ranked: Vec<(usize, usize, String)> = first_order
        .into_iter()
        .enumerate()
        .map(|(first_index, key)| (counts[&key], first_index, key))
        .collect();
    ranked.sort_by(|a, b| b.0.cmp(&a.0).then(a.1.cmp(&b.1)));

    let entries = ranked
        .into_iter()
        .map(|(count, _first_index, key)| (key, Value::Int(count as i64)))
        .collect();
    Ok(Value::Object(entries))
}
