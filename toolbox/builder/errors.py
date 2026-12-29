"""代码工坊错误类型。

错误码统一以 ``builder_`` 前缀命名，Web 层捕获后映射到
``error.<code>`` 双语键（见 ``toolbox/locales/*.json``）。
"""

from __future__ import annotations


class BuilderError(Exception):
    """可预期的业务错误；``status`` 为建议的 HTTP 状态码，``params`` 供文案插值。"""

    def __init__(self, code: str, status: int = 400, **params: object) -> None:
        super().__init__(code)
        self.code = code
        self.status = status
        self.params = params

    def to_dict(self) -> dict:
        return {"code": self.code, "params": self.params}
