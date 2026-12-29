from ...core import ToolError


MAX_PROGRAM_LENGTH = 1_048_576
MAX_STEP_LIMIT = 10_000_000
MAX_TAPE_CELLS = 1_048_576


def validate_step_limit(value: int) -> int:
    if not 1 <= value <= MAX_STEP_LIMIT:
        raise ToolError("invalid_step_limit")
    return value
