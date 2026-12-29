"""crypto 组成功 data 内说明性文本的双语对象构造。

错误通道（ToolError + ``locales/*.json``）与成功结果内的说明文本分开：
PBKDF2 弱迭代警告、强度规则/建议、估算时长等随 ``data`` 返回，采用
``{"code": 稳定机器码, "message_zh": 中文, "message_en": English, ...数值细节}``
的双语对象，``code`` 供程序消费，``message_*`` 供 CLI/HTTP/注册表直调直接阅读。

禁止把这些说明塞进 ToolError：校验失败才走错误通道，“校验通过但有风险提示”
（如弱迭代、常见密码、估算时间）属于正常成功结果。
"""

from __future__ import annotations

from typing import Any


def bi(code: str, message_zh: str, message_en: str, **details: Any) -> dict[str, Any]:
    """构造一个双语说明对象；``details`` 只允许非秘密的数值/枚举细节。"""
    item: dict[str, Any] = {
        "code": code,
        "message_zh": message_zh,
        "message_en": message_en,
    }
    if details:
        item.update(details)
    return item
