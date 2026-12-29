from ...core import ToolError
from ._shared import codec_spec


_CODES = {
    "A": ".-", "B": "-...", "C": "-.-.", "D": "-..", "E": ".", "F": "..-.",
    "G": "--.", "H": "....", "I": "..", "J": ".---", "K": "-.-", "L": ".-..",
    "M": "--", "N": "-.", "O": "---", "P": ".--.", "Q": "--.-", "R": ".-.",
    "S": "...", "T": "-", "U": "..-", "V": "...-", "W": ".--", "X": "-..-",
    "Y": "-.--", "Z": "--..",
    "0": "-----", "1": ".----", "2": "..---", "3": "...--", "4": "....-",
    "5": ".....", "6": "-....", "7": "--...", "8": "---..", "9": "----.",
    ".": ".-.-.-", ",": "--..--", "?": "..--..", "'": ".----.", "/": "-..-.",
    "(": "-.--.", ")": "-.--.-", ":": "---...", "=": "-...-", "+": ".-.-.",
    "-": "-....-", '"': ".-..-.", "@": ".--.-.", "!": "-.-.--",
}
_SYMBOLS = {pattern: symbol for symbol, pattern in _CODES.items()}


def _encode(text: str) -> str:
    if not text.isascii() or not text.strip():
        raise ToolError("unsupported_morse_text")
    try:
        return " / ".join(
            " ".join(_CODES[char] for char in word) for word in text.upper().split()
        )
    except KeyError:
        raise ToolError("unsupported_morse_text") from None


def _decode(text: str) -> str:
    words = text.split("/")
    if any(not word.strip() for word in words):
        raise ValueError
    try:
        return " ".join("".join(_SYMBOLS[code] for code in word.split()) for word in words)
    except KeyError:
        raise ValueError from None


SPEC = codec_spec("morse", "摩斯电码", "Morse code", _encode, _decode)
