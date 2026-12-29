import csv
import json
from io import StringIO

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import FormatOutput, check_unicode, invalid_json, reject_constant


def _csv_to_json(text: str) -> str:
    reader = csv.reader(StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    output = FormatOutput()
    try:
        header = next((row for row in reader if row), [])
        if not header or "" in header or len(set(header)) != len(header):
            raise ToolError("invalid_csv_header")
        output.write("[")
        first_row = True
        for row in reader:
            if not row:
                continue
            if len(row) != len(header):
                raise ToolError("csv_column_count", str(reader.line_num))
            output.write("\n  " if first_row else ",\n  ")
            output.write(json.dumps(dict(zip(header, row)), ensure_ascii=False))
            first_row = False
        output.write("]" if first_row else "\n]")
    except csv.Error:
        raise ToolError("invalid_csv", str(reader.line_num)) from None
    return output.getvalue()


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs) or "" in row:
        raise ToolError("invalid_json_table")
    return row


def _cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return value
    raise ToolError("invalid_json_table")


def _json_to_csv(text: str) -> str:
    try:
        rows = json.loads(
            text, parse_int=str, parse_float=str, parse_constant=reject_constant,
            object_pairs_hook=_unique_object,
        )
    except json.JSONDecodeError as error:
        raise invalid_json(error) from None
    except RecursionError:
        raise ToolError("invalid_json_table") from None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ToolError("invalid_json_table")
    if not rows:
        return ""
    header = list(dict.fromkeys(key for row in rows for key in row))
    if not header:
        raise ToolError("invalid_json_table")
    output = FormatOutput(newline="")
    writer = csv.writer(output)
    writer.writerow(header)
    for row in rows:
        writer.writerow(_cell(row.get(key)) for key in header)
    return output.getvalue()


def _run(*, text: str, mode: str) -> ToolResult:
    data = _csv_to_json(text) if mode == "csv_to_json" else _json_to_csv(text)
    check_unicode(data)
    return {"ok": True, "data": data}


SPEC = ToolSpec(
    id="format.csv_json",
    group="format",
    name_zh="CSV 与 JSON 互转",
    name_en="Convert CSV and JSON",
    params=(
        ParamSpec(
            "text", "text", label_zh="含表头的 CSV 或 JSON 对象数组",
            label_en="CSV with headers or JSON array of objects",
        ),
        ParamSpec(
            "mode", "enum", required=False, default="csv_to_json", choices=("csv_to_json", "json_to_csv"),
            label_zh="转换方向", label_en="Conversion direction",
        ),
    ),
    run=_run,
)
