import re
from xml.dom import Node
from xml.dom.expatbuilder import ExpatBuilderNS
from xml.parsers.expat import ExpatError
from xml.sax.saxutils import escape, quoteattr

from ...core import ParamSpec, ToolError, ToolResult, ToolSpec
from ._shared import FormatOutput


class _DocumentBuilder(ExpatBuilderNS):
    def start_doctype_decl_handler(self, *args):
        raise ToolError("xml_doctype")


def _keep_inline(node: Node) -> bool:
    if node.getAttribute("xml:space") == "preserve":
        return True
    has_markup = False
    for child in node.childNodes:
        if child.nodeType == Node.CDATA_SECTION_NODE:
            return True
        if child.nodeType == Node.TEXT_NODE:
            if child.data.strip(" \t\r\n"):
                return True
        else:
            has_markup = True
    return not has_markup


def _write_node(node: Node, output: FormatOutput, depth: int, compact: bool = False) -> None:
    if node.nodeType == Node.TEXT_NODE:
        output.write(escape(node.data, {"\r": "&#13;"}))
        return
    if node.nodeType != Node.ELEMENT_NODE:
        node.writexml(output)
        return

    output.write("<" + node.tagName)
    for name, value in node.attributes.items():
        output.write(f" {name}={quoteattr(value or '')}")
    if not node.childNodes:
        output.write("/>")
        return
    output.write(">")
    compact = compact or _keep_inline(node)
    for child in node.childNodes:
        if not compact:
            if child.nodeType == Node.TEXT_NODE:
                continue
            output.write("\n" + "  " * (depth + 1))
        _write_node(child, output, depth + 1, compact)
    if not compact:
        output.write("\n" + "  " * depth)
    output.write(f"</{node.tagName}>")


def _run(*, text: str) -> ToolResult:
    output = FormatOutput()
    try:
        document = _DocumentBuilder().parseString(text)
        declaration = re.match(r"\ufeff?(<\?xml\s.*?\?>)", text, re.DOTALL)
        if declaration:
            output.write(declaration.group(1))
        for node in document.childNodes:
            if output.tell():
                output.write("\n")
            _write_node(node, output, 0)
    except ExpatError as error:
        raise ToolError("invalid_xml", f"{error.lineno}:{error.offset + 1}") from None
    except UnicodeEncodeError:
        raise ToolError("invalid_unicode_text") from None
    except RecursionError:
        raise ToolError("xml_too_deep") from None
    return {"ok": True, "data": output.getvalue()}


SPEC = ToolSpec(
    id="format.xml",
    group="format",
    name_zh="XML 格式化",
    name_en="Format XML",
    params=(ParamSpec("text", "text", label_zh="XML 文本", label_en="XML text"),),
    run=_run,
)
