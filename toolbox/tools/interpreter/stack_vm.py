import re
from io import StringIO
from typing import TypedDict

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from .. import _native
from ._shared import MAX_PROGRAM_LENGTH, validate_step_limit


# R0 基准（benchmarks/run_benchmarks.py，2026-12-28 实测）：
# 短程序/低步数（如 45 步示例）Python 仅毫秒级，直接走权威实现；
# step_limit 为步数上限的代理指标（真实步数执行前不可知），程序文本长度
# 作为装配阶段工作量的补充阈值。任一满足才尝试 native，失败静默回退。
NATIVE_MIN_STEPS = 100_000
NATIVE_MIN_PROGRAM_CHARS = 16 * 1024
_NATIVE_TOOL_ID = "interpreter.stack_vm"
_NATIVE_ERROR_CODES = frozenset({
    "vm_input_too_large",
    "vm_instruction_limit",
    "vm_empty_program",
    "vm_invalid_label",
    "vm_duplicate_label",
    "vm_unknown_opcode",
    "vm_invalid_operand",
    "vm_invalid_jump",
    "vm_integer_overflow",
    "vm_stack_underflow",
    "vm_stack_limit",
    "vm_output_limit",
    "interpreter_step_limit",
})


_MAX_INSTRUCTIONS = 65_536
_MAX_STACK = 65_536
_MAX_OUTPUT = 1_048_576
_STACK_REQUIRED = {
    "push": 0, "pop": 1, "add": 2, "sub": 2, "dup": 1,
    "jmp": 0, "jz": 1, "print": 1, "halt": 0,
}


class _Instruction(TypedDict):
    line: int
    opcode: str
    operand: int | None


def _checked_integer(value: int, line: int) -> int:
    if not -(1 << 63) <= value < (1 << 63):
        raise ToolError("vm_integer_overflow", str(line))
    return value


def _assemble(program: str) -> list[_Instruction]:
    if len(program) > MAX_PROGRAM_LENGTH:
        raise ToolError("vm_input_too_large")
    labels: dict[str, int] = {}
    instructions: list[_Instruction] = []
    jumps: list[tuple[_Instruction, str]] = []
    for line, source in enumerate(program.splitlines(), 1):
        text = source.partition(";")[0].strip()
        if ":" in text:
            label, text = text.split(":", 1)
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", label):
                raise ToolError("vm_invalid_label", str(line))
            if label in labels:
                raise ToolError("vm_duplicate_label", str(line))
            labels[label] = len(instructions)
            text = text.strip()
        if not text:
            continue
        if len(instructions) >= _MAX_INSTRUCTIONS:
            raise ToolError("vm_instruction_limit")
        parts = text.split(maxsplit=1)
        opcode = parts[0].lower()
        if opcode not in _STACK_REQUIRED:
            raise ToolError("vm_unknown_opcode", str(line))
        needs_operand = opcode in ("push", "jmp", "jz")
        if needs_operand != (len(parts) == 2):
            raise ToolError("vm_invalid_operand", str(line))
        instruction = _Instruction(line=line, opcode=opcode, operand=None)
        if opcode == "push":
            literal = parts[1]
            if not re.fullmatch(r"[+-]?[0-9]+", literal):
                raise ToolError("vm_invalid_operand", str(line))
            digits = literal.lstrip("+-").lstrip("0") or "0"
            if len(digits) > 19:
                raise ToolError("vm_integer_overflow", str(line))
            value = -int(digits) if literal.startswith("-") else int(digits)
            instruction["operand"] = _checked_integer(value, line)
        elif opcode in ("jmp", "jz"):
            jumps.append((instruction, parts[1]))
        instructions.append(instruction)

    if not instructions:
        raise ToolError("vm_empty_program")
    for instruction, target in jumps:
        address = labels.get(target)
        if address is None or address >= len(instructions):
            raise ToolError("vm_invalid_jump", str(instruction["line"]))
        instruction["operand"] = address
    return instructions


def _execute(instructions: list[_Instruction], step_limit: int) -> ToolResult:
    stack: list[int] = []
    output = StringIO()
    program_counter = 0
    steps = 0
    while program_counter < len(instructions):
        if steps >= step_limit:
            raise ToolError("interpreter_step_limit", str(step_limit))
        instruction = instructions[program_counter]
        opcode = instruction["opcode"]
        operand = instruction["operand"]
        line = instruction["line"]
        steps += 1
        program_counter += 1
        if len(stack) < _STACK_REQUIRED[opcode]:
            raise ToolError("vm_stack_underflow", str(line))
        if opcode == "halt":
            break
        if opcode == "push":
            assert operand is not None
            stack.append(operand)
        elif opcode == "pop":
            stack.pop()
        elif opcode == "dup":
            stack.append(stack[-1])
        elif opcode in ("add", "sub"):
            right = stack.pop()
            left = stack.pop()
            value = left + right if opcode == "add" else left - right
            stack.append(_checked_integer(value, line))
        elif opcode in ("jmp", "jz"):
            assert operand is not None
            if opcode == "jmp" or stack.pop() == 0:
                program_counter = operand
        elif opcode == "print":
            output.write(f"{stack.pop()}\n")
            if output.tell() > _MAX_OUTPUT:
                raise ToolError("vm_output_limit", str(line))
        if len(stack) > _MAX_STACK:
            raise ToolError("vm_stack_limit", str(line))
    return {
        "ok": True,
        "data": {
            "instructions": instructions,
            "output": output.getvalue(),
            "stack": stack,
            "steps": steps,
        },
    }


def _run_python(*, program: str, step_limit: int) -> ToolResult:
    step_limit = validate_step_limit(step_limit)
    return _execute(_assemble(program), step_limit)


def _run(*, program: str, step_limit: int) -> ToolResult:
    # 参数绑定与 step_limit 校验始终由 Python 权威层完成（含 invalid_step_limit）。
    step_limit = validate_step_limit(step_limit)
    if step_limit >= NATIVE_MIN_STEPS or len(program) >= NATIVE_MIN_PROGRAM_CHARS:
        response = _native.call(
            _NATIVE_TOOL_ID,
            {"program": program, "step_limit": step_limit},
        )
        if response is not None:
            if response.get("ok") is True:
                return {"ok": True, "data": response["data"]}
            error = _native.error_to_tool_error(response, _NATIVE_ERROR_CODES)
            if error is not None:
                raise error
            # 未知错误码/畸形响应：回退权威 Python 实现。
    return _run_python(program=program, step_limit=step_limit)


SPEC = ToolSpec(
    id="interpreter.stack_vm",
    group="interpreter",
    name_zh="栈式虚拟机与汇编器",
    name_en="Stack VM and assembler",
    params=(
        ParamSpec("program", "text", label_zh="汇编程序", label_en="Assembly program"),
        ParamSpec(
            "step_limit", "int", required=False, default=100000,
            label_zh="最大步数（1～10000000）", label_en="Maximum steps (1–10000000)",
        ),
    ),
    run=_run,
)
