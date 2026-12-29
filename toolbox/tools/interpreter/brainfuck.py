from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import MAX_PROGRAM_LENGTH, MAX_TAPE_CELLS, validate_step_limit


_COMMANDS = ">+<-.,[]"


def _compile(code: str) -> tuple[list[str], dict[int, int]]:
    if len(code) > MAX_PROGRAM_LENGTH:
        raise ToolError("brainfuck_input_too_large")
    commands = [character for character in code if character in _COMMANDS]
    jumps: dict[int, int] = {}
    opening: list[int] = []
    for position, command in enumerate(commands):
        if command == "[":
            opening.append(position)
        elif command == "]":
            if not opening:
                raise ToolError("brainfuck_brackets")
            start = opening.pop()
            jumps[start] = position
            jumps[position] = start
    if opening:
        raise ToolError("brainfuck_brackets")
    return commands, jumps


def _run(*, code: str, input: str, step_limit: int) -> ToolResult:
    step_limit = validate_step_limit(step_limit)
    commands, jumps = _compile(code)
    try:
        input_bytes = input.encode("utf-8")
    except UnicodeEncodeError:
        raise ToolError("brainfuck_input_invalid") from None
    tape = [0]
    pointer = 0
    input_position = 0
    output = bytearray()
    program_counter = 0
    steps = 0
    while program_counter < len(commands):
        steps += 1
        if steps > step_limit:
            raise ToolError("interpreter_step_limit", str(step_limit))
        command = commands[program_counter]
        if command == ">":
            pointer += 1
            if pointer == len(tape):
                if len(tape) >= MAX_TAPE_CELLS:
                    raise ToolError("brainfuck_tape_limit")
                tape.append(0)
        elif command == "<":
            if pointer == 0:
                raise ToolError("brainfuck_pointer")
            pointer -= 1
        elif command == "+":
            tape[pointer] = (tape[pointer] + 1) & 255
        elif command == "-":
            tape[pointer] = (tape[pointer] - 1) & 255
        elif command == ".":
            output.append(tape[pointer])
        elif command == ",":
            if input_position < len(input_bytes):
                tape[pointer] = input_bytes[input_position]
                input_position += 1
            else:
                tape[pointer] = 0
        elif command == "[" and tape[pointer] == 0:
            program_counter = jumps[program_counter]
        elif command == "]" and tape[pointer] != 0:
            program_counter = jumps[program_counter]
        program_counter += 1
    return {
        "ok": True,
        "data": {
            "output": output.decode("latin-1"),
            "steps": steps,
            "pointer": pointer,
            "input_consumed": input_position,
        },
    }


SPEC = ToolSpec(
    id="interpreter.brainfuck",
    group="interpreter",
    name_zh="Brainfuck 解释器",
    name_en="Brainfuck interpreter",
    params=(
        ParamSpec("code", "text", label_zh="Brainfuck 程序", label_en="Brainfuck program"),
        ParamSpec("input", "text", required=False, default="", label_zh="输入", label_en="Input"),
        ParamSpec(
            "step_limit", "int", required=False, default=100000,
            label_zh="最大步数（1～10000000）", label_en="Maximum steps (1–10000000)",
        ),
    ),
    run=_run,
)
