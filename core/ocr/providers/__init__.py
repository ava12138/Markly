"""
OCR提供商模块

按照提供商类型组织的OCR识别器实现：
- cloud_api: 云端API提供商（阿里云、Azure等）
- vllm_api: vLLM服务提供商
- local_service: 本地服务提供商（进程隔离）
"""

# 导入所有提供商的识别器
from .cloud_api import CloudAPIRecognizer
from .local_service.recognizer import LocalRecognizer
from .fastapi_remote import FastAPIRemoteRecognizer

__all__ = [
    'CloudAPIRecognizer',
    'FastAPIRemoteRecognizer',
    'LocalRecognizer'
] 