from codecs import BOM_UTF16_LE

from ..core import ToolError


def encode_text(text: str, charset: str, *, message_key: str = "unmappable_character") -> bytes:
    try:
        if charset == "utf-16":
            return BOM_UTF16_LE + text.encode("utf-16-le", errors="strict")
        return text.encode(charset, errors="strict")
    except UnicodeEncodeError as error:
        raise ToolError(
            "unmappable_character", charset.upper(), message_key=message_key,
            position=error.start + 1, point=f"U+{ord(text[error.start]):04X}",
        ) from None
