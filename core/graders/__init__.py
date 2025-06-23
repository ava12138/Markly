"""
智能阅卷器工厂
根据指定的模式返回一个具体的阅卷器实例。
"""
from .base import BaseGrader
from .api_grader import APIGrader
from .local_grader import LocalGrader
from .curl_grader import CurlGrader

# 在这里可以添加更多阅卷器
GRADER_MAP = {
    "api": APIGrader,
    "local": LocalGrader,
    "curl": CurlGrader,
}

def get_grader(mode: str = "api", **kwargs) -> BaseGrader:
    """
    获取一个智能阅卷器的实例。

    Args:
        mode (str): 阅卷器模式，例如 "api", "local", "curl"。默认为 "api"。
        **kwargs: 传递给阅卷器构造函数的额外参数。

    Returns:
        BaseGrader: 一个具体的阅卷器实例。

    Raises:
        ValueError: 如果请求的模式不存在。
    """
    grader_class = GRADER_MAP.get(mode)
    if not grader_class:
        raise ValueError(f"未知的阅卷器模式: '{mode}'. 可用模式: {list(GRADER_MAP.keys())}")
    
    return grader_class(**kwargs) 