"""专业视角投影层（presentation projection layer）。

本包是**只依赖 core 注册表与 i18n** 的展示投影：把同一个 ToolRegistry 投影成
general/student/frontend/ops/security 五个视角的分组目录、hidden 列表与快捷入口。
它不参与工具执行、不修改 ToolSpec、不被 core 反向依赖；``profile`` 只是查询/视图
概念，绝不进入 ``/api/run`` 的 ``args``。

- ``general`` 由注册表的 10 个 canonical group 代码自动生成（order=0、default=true），
  不写 JSON，保证与注册表零漂移、旧体验不变；
- 其余 4 个视角为 ``profiles/*.json``（schema_version=1），启动时自动发现并校验；
- ``unlisted_group`` 仅作未来新增工具的安全网：已交付的 4 个 JSON 必须显式覆盖全部
  59 个工具，不允许依赖兜底。
"""

from .loader import (
    FALLBACK_UNLISTED_ID,
    GENERAL_ID,
    GENERAL_ORDER,
    ProfileError,
    UnknownProfileError,
    build_catalog,
    general_profile,
    get_profile,
    list_profiles,
    load_profiles,
    validate_profile,
)

__all__ = [
    "FALLBACK_UNLISTED_ID",
    "GENERAL_ID",
    "GENERAL_ORDER",
    "ProfileError",
    "UnknownProfileError",
    "build_catalog",
    "general_profile",
    "get_profile",
    "list_profiles",
    "load_profiles",
    "validate_profile",
]
