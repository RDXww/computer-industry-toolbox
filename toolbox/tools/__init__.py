from ..core import ToolRegistry, ToolSpec
from .encoding import (
    base32_codec,
    base64_codec,
    base64url_codec,
    charset,
    hex_codec,
    html_entities,
    jwt_decode,
    morse,
    rot13,
    unicode_escape,
    url_codec,
)
from .formats import csv_json, json_tool, xml_tool
from .hashing import (
    crc32,
    file_compare,
    file_hash,
    hmac_tool,
    md5,
    sha1,
    sha256,
    sha512,
    uuid4,
)
from .numeric import base, bitwise, bytes_units, ieee754
from .crypto import password_strength, pbkdf2, token_tool, totp_tool, jwt_tool, xor_tool
from .network import cidr, dns, http, tcp, url_parse
from .interpreter import brainfuck, expression, lisp, stack_vm
from .text import case_convert, dedup, diff, frequency, regex, sort, stats
from .time import cron, date_diff, timestamp, timezone
from .misc import codepage, color, endian, naming, randstr, uuid_parse


BUILTIN_TOOLS: tuple[ToolSpec, ...] = (
    base64_codec.SPEC,
    base64url_codec.SPEC,
    jwt_decode.SPEC,
    base32_codec.SPEC,
    hex_codec.SPEC,
    url_codec.SPEC,
    html_entities.SPEC,
    charset.SPEC,
    unicode_escape.SPEC,
    morse.SPEC,
    rot13.SPEC,
    md5.SPEC,
    sha1.SPEC,
    sha256.SPEC,
    sha512.SPEC,
    hmac_tool.SPEC,
    crc32.SPEC,
    file_hash.SPEC,
    file_compare.SPEC,
    uuid4.SPEC,
    pbkdf2.SPEC,
    password_strength.SPEC,
    token_tool.SPEC,
    totp_tool.SPEC,
    jwt_tool.SPEC,
    xor_tool.SPEC,
    base.SPEC,
    bitwise.SPEC,
    ieee754.SPEC,
    bytes_units.SPEC,
    stats.SPEC,
    frequency.SPEC,
    dedup.SPEC,
    sort.SPEC,
    case_convert.SPEC,
    diff.SPEC,
    regex.SPEC,
    json_tool.SPEC,
    xml_tool.SPEC,
    csv_json.SPEC,
    timestamp.SPEC,
    date_diff.SPEC,
    timezone.SPEC,
    cron.SPEC,
    cidr.SPEC,
    url_parse.SPEC,
    tcp.SPEC,
    dns.SPEC,
    http.SPEC,
    expression.SPEC,
    brainfuck.SPEC,
    lisp.SPEC,
    stack_vm.SPEC,
    color.SPEC,
    endian.SPEC,
    codepage.SPEC,
    randstr.SPEC,
    naming.SPEC,
    uuid_parse.SPEC,
)


def build_registry() -> ToolRegistry:
    return ToolRegistry(BUILTIN_TOOLS)
