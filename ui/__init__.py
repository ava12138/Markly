"""UI 层包
仅包含与界面渲染相关的组件，不应包含业务逻辑。"""

__all__ = [
    "UIConfig",
    "BaseUIComponents",
    "GradingUIComponents",
    "PaperInputUIComponents",
]

# 本包级别简易导出，方便外部 from ui import GradingUIComponents 等写法。
from .base_components import UIConfig, BaseUIComponents  # noqa: E402 F401
from .grading_components import GradingUIComponents  # noqa: E402 F401
from .paper_input_components import PaperInputUIComponents  # noqa: E402 F401 