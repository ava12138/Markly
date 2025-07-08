"""UI 层包
仅包含与界面渲染相关的组件，不应包含业务逻辑。"""

__all__ = [
    "BaseUIComponents",
    "GradingUIComponents",
    "PaperInputUIComponents",
    "AuthUIComponents",
]

# 本包级别简易导出，方便外部 from ui import BaseUIComponents 等写法。
# 注意：为避免循环依赖，此处只导出最基础的组件。
# 各业务专用组件（如GradingUI等）应由使用方按需从具体模块导入。
from .base_components import BaseUIComponents  # noqa: E402 F401
from .grading_components import GradingUIComponents  # noqa: E402 F401
from .paper_input_components import PaperInputUIComponents  # noqa: E402 F401
from .auth_components import AuthUIComponents  # noqa: E402 F401 