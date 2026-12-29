//! 零第三方依赖的最小 JSON 解析/序列化（仅覆盖 sidecar 协议所需子集）。
//!
//! 解析支持：对象/数组/字符串（含 `\uXXXX` 与代理对）/整数/浮点/bool/null；
//! 序列化保证字符串正确转义、对象保持插入顺序。协议输入全部来自本机 Python
//! 桥接（`json.dumps(ensure_ascii=False)`），但解析器对任意合法 JSON 保持健壮。

use std::collections::VecDeque;

#[derive(Debug, Clone)]
pub enum Value {
    Null,
    Bool(bool),
    Int(i64),
    Float(f64),
    Str(String),
    Array(Vec<Value>),
    Object(Vec<(String, Value)>),
}

impl Value {
    pub fn as_str(&self) -> Option<&str> {
        match self {
            Value::Str(s) => Some(s),
            _ => None,
        }
    }

    pub fn as_i64(&self) -> Option<i64> {
        match self {
            Value::Int(i) => Some(*i),
            _ => None,
        }
    }

    pub fn as_object(&self) -> Option<&Vec<(String, Value)>> {
        match self {
            Value::Object(items) => Some(items),
            _ => None,
        }
    }

    pub fn get(&self, key: &str) -> Option<&Value> {
        self.as_object()
            .and_then(|items| items.iter().find(|(k, _)| k == key).map(|(_, v)| v))
    }

    pub fn object(items: Vec<(String, Value)>) -> Value {
        Value::Object(items)
    }

    pub fn string(s: impl Into<String>) -> Value {
        Value::Str(s.into())
    }
}

// ---------------------------------------------------------------------------
// 解析
// ---------------------------------------------------------------------------

pub fn parse(input: &str) -> Result<Value, String> {
    let mut parser = Parser {
        chars: input.chars().collect::<VecDeque<char>>(),
    };
    parser.skip_ws();
    let value = parser.parse_value()?;
    parser.skip_ws();
    if !parser.chars.is_empty() {
        return Err("trailing characters".to_string());
    }
    Ok(value)
}

struct Parser {
    chars: VecDeque<char>,
}

impl Parser {
    fn peek(&mut self) -> Option<char> {
        self.chars.front().copied()
    }

    fn next(&mut self) -> Option<char> {
        self.chars.pop_front()
    }

    fn skip_ws(&mut self) {
        while matches!(self.peek(), Some(' ' | '\t' | '\n' | '\r')) {
            self.next();
        }
    }

    fn expect(&mut self, expected: char) -> Result<(), String> {
        match self.next() {
            Some(c) if c == expected => Ok(()),
            other => Err(format!("expected {expected:?}, got {other:?}")),
        }
    }

    fn parse_value(&mut self) -> Result<Value, String> {
        self.skip_ws();
        match self.peek() {
            Some('{') => self.parse_object(),
            Some('[') => self.parse_array(),
            Some('"') => Ok(Value::Str(self.parse_string()?)),
            Some('t') => self.parse_literal("true", Value::Bool(true)),
            Some('f') => self.parse_literal("false", Value::Bool(false)),
            Some('n') => self.parse_literal("null", Value::Null),
            Some(c) if c == '-' || c.is_ascii_digit() => self.parse_number(),
            other => Err(format!("unexpected token {other:?}")),
        }
    }

    fn parse_literal(&mut self, literal: &str, value: Value) -> Result<Value, String> {
        for expected in literal.chars() {
            if self.next() != Some(expected) {
                return Err(format!("invalid literal {literal}"));
            }
        }
        Ok(value)
    }

    fn parse_object(&mut self) -> Result<Value, String> {
        self.expect('{')?;
        let mut items = Vec::new();
        self.skip_ws();
        if self.peek() == Some('}') {
            self.next();
            return Ok(Value::Object(items));
        }
        loop {
            self.skip_ws();
            if self.peek() != Some('"') {
                return Err("expected string key".to_string());
            }
            let key = self.parse_string()?;
            self.skip_ws();
            self.expect(':')?;
            let value = self.parse_value()?;
            items.push((key, value));
            self.skip_ws();
            match self.next() {
                Some(',') => continue,
                Some('}') => break,
                other => return Err(format!("expected ',' or '}}', got {other:?}")),
            }
        }
        Ok(Value::Object(items))
    }

    fn parse_array(&mut self) -> Result<Value, String> {
        self.expect('[')?;
        let mut items = Vec::new();
        self.skip_ws();
        if self.peek() == Some(']') {
            self.next();
            return Ok(Value::Array(items));
        }
        loop {
            items.push(self.parse_value()?);
            self.skip_ws();
            match self.next() {
                Some(',') => continue,
                Some(']') => break,
                other => return Err(format!("expected ',' or ']', got {other:?}")),
            }
        }
        Ok(Value::Array(items))
    }

    fn parse_string(&mut self) -> Result<String, String> {
        self.expect('"')?;
        let mut output = String::new();
        loop {
            match self.next() {
                None => return Err("unterminated string".to_string()),
                Some('"') => break,
                Some('\\') => match self.next() {
                    Some('"') => output.push('"'),
                    Some('\\') => output.push('\\'),
                    Some('/') => output.push('/'),
                    Some('b') => output.push('\u{0008}'),
                    Some('f') => output.push('\u{000C}'),
                    Some('n') => output.push('\n'),
                    Some('r') => output.push('\r'),
                    Some('t') => output.push('\t'),
                    Some('u') => {
                        let high = self.parse_hex4()?;
                        let code = if (0xD800..=0xDBFF).contains(&high) {
                            // 高代理项后必须跟 \uXXXX 低代理项。
                            if self.next() != Some('\\') || self.next() != Some('u') {
                                return Err("expected low surrogate".to_string());
                            }
                            let low = self.parse_hex4()?;
                            if !(0xDC00..=0xDFFF).contains(&low) {
                                return Err("invalid low surrogate".to_string());
                            }
                            0x10000 + ((high - 0xD800) << 10) + (low - 0xDC00)
                        } else if (0xDC00..=0xDFFF).contains(&high) {
                            return Err("unexpected low surrogate".to_string());
                        } else {
                            high
                        };
                        match char::from_u32(code) {
                            Some(ch) => output.push(ch),
                            None => return Err("invalid unicode code point".to_string()),
                        }
                    }
                    other => return Err(format!("invalid escape {other:?}")),
                },
                Some(ch) => output.push(ch),
            }
        }
        Ok(output)
    }

    fn parse_hex4(&mut self) -> Result<u32, String> {
        let mut value = 0u32;
        for _ in 0..4 {
            let ch = self.next().ok_or("short \\u escape")?;
            let digit = ch.to_digit(16).ok_or("invalid hex digit")?;
            value = value * 16 + digit;
        }
        Ok(value)
    }

    fn parse_number(&mut self) -> Result<Value, String> {
        let mut raw = String::new();
        if self.peek() == Some('-') {
            raw.push(self.next().unwrap());
        }
        let mut is_float = false;
        while let Some(ch) = self.peek() {
            if ch.is_ascii_digit() {
                raw.push(self.next().unwrap());
            } else if matches!(ch, '.' | 'e' | 'E' | '+' | '-') {
                is_float = true;
                raw.push(self.next().unwrap());
            } else {
                break;
            }
        }
        if is_float {
            raw.parse::<f64>()
                .map(Value::Float)
                .map_err(|_| format!("invalid number {raw}"))
        } else {
            raw.parse::<i64>()
                .map(Value::Int)
                .map_err(|_| format!("invalid integer {raw}"))
        }
    }
}

// ---------------------------------------------------------------------------
// 序列化
// ---------------------------------------------------------------------------

pub fn to_string(value: &Value) -> String {
    let mut out = String::new();
    write_value(&mut out, value);
    out
}

fn write_value(out: &mut String, value: &Value) {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Float(f) => out.push_str(&f.to_string()),
        Value::Str(s) => write_string(out, s),
        Value::Array(items) => {
            out.push('[');
            for (index, item) in items.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                write_value(out, item);
            }
            out.push(']');
        }
        Value::Object(items) => {
            out.push('{');
            for (index, (key, item)) in items.iter().enumerate() {
                if index > 0 {
                    out.push(',');
                }
                write_string(out, key);
                out.push(':');
                write_value(out, item);
            }
            out.push('}');
        }
    }
}

fn write_string(out: &mut String, s: &str) {
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{0008}' => out.push_str("\\b"),
            '\u{000C}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
}
