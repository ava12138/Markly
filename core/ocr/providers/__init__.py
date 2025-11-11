"""
OCR提供商模块（仅保留本地识别器）

按照提供商类型组织的OCR识别器实现：
- local_service: 本地服务提供商（进程隔离）
"""

# 仅导出本地识别器
from .local_service.recognizer import LocalRecognizer

__all__ = [
    'LocalRecognizer'
]