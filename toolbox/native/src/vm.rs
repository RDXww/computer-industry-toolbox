//! `interpreter.stack_vm` 的 Rust 等价实现（汇编器 + 栈式虚拟机）。
//!
//! 逐值移植 `toolbox/tools/interpreter/stack_vm.py`：
//! - 行切分复用 Python `str.splitlines()` 语义；
//! - 标签地址在汇编后解析；i64 溢出、栈/输出/指令/程序长度上限与错误码、
//!   field（行号字符串；step_limit 错误时为上限值字符串）完全对齐；
//! - 步数判定时机为循环顶部 `steps >= step_limit`，先于取指。

use std::collections::HashMap;

use crate::diff::splitlines_py;
use crate::json::Value;
use crate::SidecarError;

const MAX_PROGRAM_LENGTH: usize = 1_048_576;
const MAX_INSTRUCTIONS: usize = 65_536;
const MAX_STACK: usize = 65_536;
const MAX_OUTPUT: usize = 1_048_576;

#[derive(Clone)]
struct Instruction {
    line: usize,
    opcode: String,
    operand: Option<i64>,
}

fn error(code: &str, field: Option<String>) -> SidecarError {
    SidecarError::new(code, field)
}

fn line_error(code: &str, line: usize) -> SidecarError {
    SidecarError::new(code, Some(line.to_string()))
}

fn is_valid_label(label: &str) -> bool {
    let mut chars = label.chars();
    match chars.next() {
        Some(first) if first.is_ascii_alphabetic() || first == '_' => {}
        _ => return false,
    }
    chars.all(|ch| ch.is_ascii_alphanumeric() || ch == '_')
}

fn is_integer_literal(literal: &str) -> bool {
    let mut chars = literal.chars();
    match chars.next() {
        Some('+' | '-') => {}
        Some(first) if first.is_ascii_digit() => {
            // 首字符已是数字，继续校验其余字符。
            return chars.all(|ch| ch.is_ascii_digit());
        }
        _ => return false,
    }
    let rest = chars.as_str();
    !rest.is_empty() && rest.chars().all(|ch| ch.is_ascii_digit())
}

fn assemble(program: &str) -> Result<Vec<Instruction>, SidecarError> {
    if program.chars().count() > MAX_PROGRAM_LENGTH {
        return Err(error("vm_input_too_large", None));
    }

    let mut labels: HashMap<String, usize> = HashMap::new();
    let mut instructions: Vec<Instruction> = Vec::new();
    let mut jumps: Vec<(usize, String)> = Vec::new();

    for (line_number, source) in splitlines_py(program).iter().enumerate() {
        let line = line_number + 1;
        let without_comment = source.split(';').next().unwrap_or("");
        let mut text = without_comment.trim();

        if let Some(colon) = text.find(':') {
            let label = &text[..colon];
            let rest = &text[colon + 1..];
            if !is_valid_label(label) {
                return Err(line_error("vm_invalid_label", line));
            }
            if labels.contains_key(label) {
                return Err(line_error("vm_duplicate_label", line));
            }
            labels.insert(label.to_string(), instructions.len());
            text = rest.trim();
        }

        if text.is_empty() {
            continue;
        }
        if instructions.len() >= MAX_INSTRUCTIONS {
            // 与 Python 权威实现一致：该错误不携带行号 field。
            return Err(error("vm_instruction_limit", None));
        }

        let parts: Vec<&str> = text.split_whitespace().collect();
        let opcode = parts[0].to_ascii_lowercase();
        const REQUIRED: [&str; 9] = [
            "push", "pop", "add", "sub", "dup", "jmp", "jz", "print", "halt",
        ];
        if !REQUIRED.contains(&opcode.as_str()) {
            return Err(line_error("vm_unknown_opcode", line));
        }
        let needs_operand = matches!(opcode.as_str(), "push" | "jmp" | "jz");
        if needs_operand != (parts.len() == 2) {
            return Err(line_error("vm_invalid_operand", line));
        }

        let mut instruction = Instruction {
            line,
            opcode: opcode.clone(),
            operand: None,
        };

        if opcode == "push" {
            let literal = parts[1];
            if !is_integer_literal(literal) {
                return Err(line_error("vm_invalid_operand", line));
            }
            let negative = literal.starts_with('-');
            let digits = literal
                .trim_start_matches(['+', '-'])
                .trim_start_matches('0');
            let digits = if digits.is_empty() { "0" } else { digits };
            if digits.len() > 19 {
                return Err(line_error("vm_integer_overflow", line));
            }
            // 用 i128 解析以正确接受 i64::MIN（-9223372036854775808）。
            let magnitude: i128 = digits
                .parse()
                .map_err(|_| line_error("vm_integer_overflow", line))?;
            let value = if negative { -magnitude } else { magnitude };
            if value < i64::MIN as i128 || value > i64::MAX as i128 {
                return Err(line_error("vm_integer_overflow", line));
            }
            instruction.operand = Some(value as i64);
        } else if opcode == "jmp" || opcode == "jz" {
            jumps.push((instructions.len(), parts[1].to_string()));
        }

        instructions.push(instruction);
    }

    if instructions.is_empty() {
        return Err(error("vm_empty_program", None));
    }

    for (index, target) in jumps {
        let address = labels.get(&target).copied();
        match address {
            Some(address) if address < instructions.len() => {
                instructions[index].operand = Some(address as i64);
            }
            _ => return Err(line_error("vm_invalid_jump", instructions[index].line)),
        }
    }

    Ok(instructions)
}

fn stack_required(opcode: &str) -> usize {
    match opcode {
        "pop" | "dup" | "jz" | "print" => 1,
        "add" | "sub" => 2,
        _ => 0,
    }
}

fn execute(instructions: &[Instruction], step_limit: i64) -> Result<Value, SidecarError> {
    let mut stack: Vec<i64> = Vec::new();
    let mut output = String::new();
    let mut pc: usize = 0;
    let mut steps: i64 = 0;

    while pc < instructions.len() {
        // 与 Python 一致：步数判定在取指之前。
        if steps >= step_limit {
            return Err(error(
                "interpreter_step_limit",
                Some(step_limit.to_string()),
            ));
        }
        let instruction = &instructions[pc];
        let opcode = instruction.opcode.as_str();
        let operand = instruction.operand;
        let line = instruction.line;

        steps += 1;
        pc += 1;

        if stack.len() < stack_required(opcode) {
            return Err(line_error("vm_stack_underflow", line));
        }
        if opcode == "halt" {
            break;
        }

        match opcode {
            "push" => stack.push(operand.expect("push operand")),
            "pop" => {
                stack.pop();
            }
            "dup" => {
                let value = *stack.last().expect("dup arity checked");
                stack.push(value);
            }
            "add" | "sub" => {
                let right = stack.pop().expect("arity checked");
                let left = stack.pop().expect("arity checked");
                let value = if opcode == "add" {
                    left.checked_add(right)
                } else {
                    left.checked_sub(right)
                };
                let value = value.ok_or_else(|| line_error("vm_integer_overflow", line))?;
                stack.push(value);
            }
            "jmp" | "jz" => {
                let take_jump = if opcode == "jmp" {
                    true
                } else {
                    stack.pop().expect("jz arity checked") == 0
                };
                if take_jump {
                    pc = operand.expect("jump operand") as usize;
                }
            }
            "print" => {
                let value = stack.pop().expect("print arity checked");
                output.push_str(&value.to_string());
                output.push('\n');
                // Python StringIO.tell() 为字符数；输出仅 ASCII（i64 + 换行），字节数等价。
                if output.len() > MAX_OUTPUT {
                    return Err(line_error("vm_output_limit", line));
                }
            }
            _ => unreachable!("opcode validated during assembly"),
        }

        if stack.len() > MAX_STACK {
            return Err(line_error("vm_stack_limit", line));
        }
    }

    let instruction_values: Vec<Value> = instructions
        .iter()
        .map(|instruction| {
            Value::object(vec![
                ("line".to_string(), Value::Int(instruction.line as i64)),
                ("opcode".to_string(), Value::string(instruction.opcode.clone())),
                (
                    "operand".to_string(),
                    match instruction.operand {
                        Some(value) => Value::Int(value),
                        None => Value::Null,
                    },
                ),
            ])
        })
        .collect();

    Ok(Value::object(vec![
        ("instructions".to_string(), Value::Array(instruction_values)),
        ("output".to_string(), Value::string(output)),
        (
            "stack".to_string(),
            Value::Array(stack.iter().map(|value| Value::Int(*value)).collect()),
        ),
        ("steps".to_string(), Value::Int(steps)),
    ]))
}

pub fn run(params: &Value) -> Result<Value, SidecarError> {
    let program = params
        .get("program")
        .and_then(Value::as_str)
        .ok_or_else(|| SidecarError::new("invalid_text", None))?;
    let step_limit = params
        .get("step_limit")
        .and_then(Value::as_i64)
        .ok_or_else(|| SidecarError::new("invalid_int", None))?;
    if !(1..=10_000_000).contains(&step_limit) {
        // Python 绑定层已先校验；这里为协议纵深防御，code 与 locale 既有键一致。
        return Err(error("invalid_step_limit", None));
    }
    let instructions = assemble(program)?;
    execute(&instructions, step_limit)
}
