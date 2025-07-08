from __future__ import annotations

"""utils.api_client
统一的后端API客户端，封装所有API调用
"""

import os
from typing import List, Dict, Any, Optional
import requests
import base64
from dotenv import load_dotenv
import streamlit as st

from schemas import ExamPaper

# 在读取环境变量前加载 .env（override=True 允许运行时修改）
load_dotenv(override=True)

class APIClient:
    """统一的后端API客户端"""
    
    def __init__(self):
        self.api_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
        self.timeout = int(os.getenv("API_TIMEOUT", "30"))
    
    def _get_headers(self) -> Dict[str, str]:
        """获取请求头，包含认证信息"""
        headers = {"Content-Type": "application/json"}
        
        # 尝试从session_state获取认证token
        if hasattr(st, 'session_state') and hasattr(st.session_state, 'auth_token'):
            if st.session_state.auth_token:
                headers["Authorization"] = f"Bearer {st.session_state.auth_token}"
        
        return headers
    
    def _request(self, method: str, endpoint: str, **kwargs) -> requests.Response:
        """统一的请求方法"""
        url = f"{self.api_base.rstrip('/')}/{endpoint.lstrip('/')}"
        headers = self._get_headers()
        
        # 合并用户传入的headers
        if 'headers' in kwargs:
            headers.update(kwargs['headers'])
        
        kwargs['headers'] = headers
        kwargs.setdefault('timeout', self.timeout)
        
        response = requests.request(method, url, **kwargs)
        response.raise_for_status()
        return response
    
    # ==================== 认证相关API ====================
    
    def login(self, username: str, password: str) -> Dict[str, Any]:
        """用户登录"""
        response = self._request(
            "POST", 
            "/auth/login",
            json={"username": username, "password": password}
        )
        return response.json()
    
    def logout(self) -> Dict[str, Any]:
        """用户登出"""
        response = self._request("POST", "/auth/logout")
        return response.json()
    
    def register(self, username: str, password: str, full_name: str = None) -> Dict[str, Any]:
        """用户注册"""
        data = {"username": username, "password": password}
        if full_name:
            data["full_name"] = full_name
            
        response = self._request("POST", "/auth/register", json=data)
        return response.json()
    
    def check_auth(self) -> Dict[str, Any]:
        """检查认证状态"""
        response = self._request("GET", "/auth/check")
        return response.json()
    
    def get_current_user(self) -> Dict[str, Any]:
        """获取当前用户信息"""
        response = self._request("GET", "/auth/me")
        return response.json()
    
    # ==================== 用户管理API ====================
    
    def list_users(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """获取用户列表"""
        params = {"active_only": active_only}
        response = self._request("GET", "/users", params=params)
        return response.json().get("users", [])
    
    def get_user(self, user_id: int) -> Dict[str, Any]:
        """获取用户详情"""
        response = self._request("GET", f"/users/{user_id}")
        return response.json()
    
    def update_user(self, user_id: int, **updates) -> Dict[str, Any]:
        """更新用户信息"""
        response = self._request("PUT", f"/users/{user_id}", json=updates)
        return response.json()
    
    def delete_user(self, user_id: int) -> Dict[str, Any]:
        """删除用户"""
        response = self._request("DELETE", f"/users/{user_id}")
        return response.json()
    
    def get_user_grading_history(self, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        """获取用户阅卷历史"""
        params = {"limit": limit}
        response = self._request("GET", f"/users/{user_id}/grading-history", params=params)
        return response.json()
    
    # ==================== 核心业务API ====================
    
    def ocr(
        self,
        img_bytes: bytes,
        *,
        exam_id: str,
        student_id: int,
        question_id: int,
        mode: str = "local",
        question_type: str | None = None,
    ) -> str:
        """OCR识别"""
        data = {
            "exam_id": exam_id,
            "student_id": student_id,
            "question_id": question_id,
            "mode": mode,
            "image_b64": base64.b64encode(img_bytes).decode(),
        }
        if question_type:
            data["question_type"] = question_type

        # 对于Form数据，需要设置正确的Content-Type
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        response = self._request("POST", "/ocr/", data=data, headers=headers)
        return response.json()["text"]
    
    def grade(
        self,
        *,
        exam_id: str,
        student_id: int,
        answers: List[Dict[str, Any]],
        mode: str = "local",
        user_id: int = None,
    ) -> List[Dict[str, Any]]:
        """智能评分"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "answers": answers,
            "mode": mode,
        }
        if user_id is not None:
            payload["user_id"] = user_id
        
        response = self._request("POST", "/grade/", json=payload)
        return response.json()["results"]
    
    def get_student_results(self, exam_id: str, student_id: int) -> List[Dict[str, Any]]:
        """获取学生结果"""
        response = self._request("GET", f"/results/{exam_id}/{student_id}")
        return response.json()["results"]
    
    def patch_ocr_text(
        self, 
        exam_id: str, 
        student_id: int, 
        question_id: int, 
        text: str, 
        user_id: int = None
    ) -> Dict[str, Any]:
        """更新OCR识别文本"""
        payload = {"recognized_text": text}
        if user_id is not None:
            payload["user_id"] = user_id
        
        response = self._request(
            "PATCH", 
            f"/results/ocr/{exam_id}/{student_id}/{question_id}",
            json=payload
        )
        return response.json()
    
    def list_exams(self) -> List[Dict[str, Any]]:
        """获取试卷列表"""
        response = self._request("GET", "/exams/")
        return response.json().get("exams", [])
    
    def get_exam_detail(self, exam_id: str) -> Dict[str, Any]:
        """获取试卷详情"""
        response = self._request("GET", f"/exams/{exam_id}")
        return response.json()
    
    def get_exam_info(self, exam_id: str) -> Dict[str, Any]:
        """获取考试基本信息（名称等）"""
        try:
            response = self._request("GET", f"/exams/{exam_id}")
            return response.json()
        except Exception:
            return {"name": exam_id}
    
    def get_student_info(self, student_id: int) -> Dict[str, Any]:
        """获取学生基本信息（密号等）"""
        try:
            response = self._request("GET", f"/students/info/{student_id}")
            return response.json()
        except Exception:
            return {"secret_code": str(student_id)}
    
    def list_students(self, exam_id: str, *, limit: int | None = None) -> List[Dict[str, Any]]:
        """获取学生列表"""
        params = {"limit": limit} if limit is not None else None
        response = self._request("GET", f"/students/{exam_id}", params=params)
        return response.json().get("students", [])
    
    def list_images(self, exam_id: str) -> List[Dict[str, Any]]:
        """获取图片列表"""
        response = self._request("GET", f"/images/{exam_id}")
        return response.json().get("images", [])
    
    def list_images_by_student(
        self, 
        exam_id: str, 
        student_id: int, 
        question_id: int | None = None
    ) -> List[Dict[str, Any]]:
        """按学生获取图片列表"""
        params = {"question_id": question_id} if question_id is not None else None
        response = self._request("GET", f"/images/{exam_id}/{student_id}", params=params)
        return response.json().get("images", [])

    def create_exam(self, exam_paper: "ExamPaper", img_root_path: Optional[str] = None) -> Dict[str, Any]:
        """创建或更新试卷"""
        # Pydantic对象需要序列化为原生dict，否则 requests 无法JSON编码
        payload = {
            "exam_paper": exam_paper.dict() if hasattr(exam_paper, "dict") else exam_paper,
            "img_root_path": img_root_path,
        }
        response = self._request("POST", "/exams/", json=payload)
        return response.json()


# 全局API客户端实例
api_client = APIClient()

# 导出API客户端实例
__all__ = ["api_client"] 