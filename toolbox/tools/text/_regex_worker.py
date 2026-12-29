import json
import re
import sys


_MAX_RESULT = 4 * 1024 * 1024


class _ResultTooLarge(Exception):
    pass


def _execute(*, pattern: str, text: str, replacement: str) -> dict:
    try:
        expression = re.compile(pattern)
    except (re.error, ValueError, OverflowError, RecursionError):
        return {"error": "invalid_regex"}

    matches = []
    remaining = _MAX_RESULT - len(text)
    escapes = replacement.count("\\")

    def replace(match: re.Match) -> str:
        nonlocal remaining
        lengths = [end - start for start, end in match.regs]
        if sum(lengths) > remaining or escapes * max(lengths) > _MAX_RESULT:
            raise _ResultTooLarge
        expanded = match.expand(replacement) if escapes else replacement
        record = {
            "text": match.group(),
            "start": match.start(),
            "end": match.end(),
            "groups": match.groups(),
            "named_groups": match.groupdict(),
        }
        remaining -= len(json.dumps(record)) + len(expanded)
        if remaining < 0:
            raise _ResultTooLarge
        matches.append(record)
        return expanded

    try:
        preview = expression.sub(replace, text)
        if not matches and escapes:
            expression.sub(replacement, "", count=1)
    except _ResultTooLarge:
        return {"error": "regex_result_too_large"}
    except (re.error, IndexError, ValueError, OverflowError):
        return {"error": "invalid_regex_replacement"}

    return {"data": {
        "matched": bool(matches),
        "count": len(matches),
        "matches": matches,
        "replacement_preview": preview,
    }}


if __name__ == "__main__":
    result = _execute(**json.load(sys.stdin.buffer))
    sys.stdout.buffer.write(json.dumps(result).encode("ascii"))
