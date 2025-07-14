from __future__ import annotations

"""utils.api_client
统一的后端API客户端，封装所有API调用
"""

import os
from typing import List, Dict, Any, Optional
import requests
import streamlit as st

from schemas import ExamPaper
from utils.image_utils import bytes_to_base64

# 在读取环境变量前加载 .env（override=True 允许运行时修改）
from dotenv import load_dotenv
load_dotenv(override=True)

class APIClient:
    """统一的后端API客户端"""
    
    def __init__(self):
        self.api_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
        self.timeout = int(os.getenv("API_TIMEOUT", "90"))
    
    def _get_headers(self) -> Dict[str, str]:
        """获取请求头，包含认证信息。在非Streamlit环境中会静默失败。"""
        headers = {"Content-Type": "application/json"}
        
        try:
            # 尝试从session_state获取认证token
            # 这只在Streamlit环境中有效
            if hasattr(st, 'session_state') and st.session_state.get('auth_token'):
                headers["Authorization"] = f"Bearer {st.session_state.auth_token}"
        except Exception:
            # 在后台任务等非Streamlit环境中，访问st.session_state会失败
            # 此处静默处理，允许无认证的API调用（例如访问公开端点）
            pass
        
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

    # ==================== 配置相关API ====================
    
    def get_available_modes(self) -> Dict[str, List[str]]:
        """获取可用的OCR和Grader模式"""
        response = self._request("GET", "/config/modes")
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
            "image_b64": bytes_to_base64(img_bytes),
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
        skip_history: bool = False,  # 🔧 NEW: 支持跳过历史记录
    ) -> List[Dict[str, Any]]:
        """智能评分"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "answers": answers,
            "mode": mode,
            "skip_history": skip_history,  # 传递skip_history参数
        }
        if user_id is not None:
            payload["user_id"] = user_id
        
        response = self._request("POST", "/grade/", json=payload)
        return response.json()["results"]
    
    def get_ocr_result(self, exam_id: str, student_id: int, question_id: int) -> Dict[str, Any]:
        """获取OCR识别结果"""
        response = self._request("GET", f"/results/ocr/{exam_id}/{student_id}/{question_id}")
        return response.json()
    
    def get_grade_result(self, exam_id: str, student_id: int, question_id: int) -> Dict[str, Any]:
        """获取评分结果"""
        response = self._request("GET", f"/results/grade/{exam_id}/{student_id}/{question_id}")
        return response.json()
    
    def calculate_student_total_score(self, exam_id: str, student_id: int) -> Dict[str, Any]:
        """计算学生总分"""
        response = self._request("POST", f"/results/total-score/{exam_id}/{student_id}")
        return response.json()
    
    def get_exam_paper(self, exam_id: str):
        """获取试卷对象（包含题目信息）- 通过HTTP API"""
        response = self._request("GET", f"/exams/{exam_id}")
        return response.json()  # 返回字典格式的试卷数据
    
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

    def get_display_student(self, exam_id: str) -> Optional[Dict[str, Any]]:
        """获取用于UI展示的第一个学生"""
        try:
            response = self._request("GET", f"/students/display/{exam_id}")
            return response.json()
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                return None
            raise
    
    def list_images(self, exam_id: str) -> List[Dict[str, Any]]:
        """获取图片列表"""
        response = self._request("GET", f"/images/{exam_id}")
        return response.json().get("images", [])

    def assign_image(self, exam_id: str, student_id: int, question_id: int) -> Optional[str]:
        """为指定题目分配图片路径"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "question_id": question_id,
        }
        response = self._request("POST", "/images/assign-image", json=payload)
        return response.json().get("path")

    def create_exam(self, exam_paper: "ExamPaper", img_root_path: Optional[str] = None) -> Dict[str, Any]:
        """创建或更新试卷"""
        # Pydantic对象需要序列化为原生dict，否则 requests 无法JSON编码
        payload = {
            "exam_paper": exam_paper.dict() if hasattr(exam_paper, "dict") else exam_paper,
            "img_root_path": img_root_path,
        }
        response = self._request("POST", "/exams/", json=payload)
        return response.json()
    
    # ==================== 统计信息API ====================
    
    def get_system_overview(self) -> Dict[str, Any]:
        """获取系统概览统计"""
        response = self._request("GET", "/stats/overview")
        return response.json()

    
    def get_exam_stats(self, exam_id: str) -> Dict[str, Any]:
        """获取试卷统计信息"""
        response = self._request("GET", f"/stats/exam/{exam_id}")
        return response.json()
    
    def get_student_completion_status(self, exam_id: str, student_id: int) -> Dict[str, Any]:
        """获取学生完成状态"""
        response = self._request("GET", f"/students/completion-status/{exam_id}/{student_id}")
        return response.json()
    
    # ==================== 任务控制API ====================
    
    def stop_ocr_service(self) -> Dict[str, Any]:
        """停止OCR服务"""
        response = self._request("POST", "/control/stop-ocr")
        return response.json()
    
    def restart_ocr_service(self) -> Dict[str, Any]:
        """重启OCR服务"""
        response = self._request("POST", "/control/restart-ocr")
        return response.json()
    
    def get_ocr_service_status(self) -> Dict[str, Any]:
        """获取OCR服务状态"""
        response = self._request("GET", "/control/ocr-status")
        return response.json()
    

    
# 全局API客户端实例
api_client = APIClient()

# 导出API客户端实例
__all__ = ["api_client"] 