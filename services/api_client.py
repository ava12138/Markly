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

# 在读取环境变量前加载 .env（不覆盖已有环境变量，便于启动脚本传入 FASTAPI_BASE 等）
from dotenv import load_dotenv
load_dotenv(override=False)

class APIClient:
    """统一的后端API客户端"""
    
    def __init__(self):
        self.api_base = os.getenv("FASTAPI_BASE", "http://localhost:8088")
        self.timeout = int(os.getenv("API_TIMEOUT", "15"))  # 短任务默认超时
        self.long_timeout = int(os.getenv("LONG_API_TIMEOUT", "120"))  # 长任务默认超时
    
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
    
    def _request(self, method: str, endpoint: str, timeout: int = None, **kwargs) -> requests.Response:
        """统一的请求方法，支持自定义timeout"""
        url = f"{self.api_base.rstrip('/')}/{endpoint.lstrip('/')}"
        headers = self._get_headers()
        
        # 合并用户传入的headers
        if 'headers' in kwargs:
            headers.update(kwargs['headers'])
        
        kwargs['headers'] = headers
        if timeout is not None:
            kwargs['timeout'] = timeout
        else:
            kwargs.setdefault('timeout', self.timeout)
        
        response = requests.request(method, url, **kwargs)
        
        # 422错误时打印详细信息
        if response.status_code == 422:
            print(f"🚨 422错误详情:")
            print(f"  URL: {url}")
            print(f"  方法: {method}")
            print(f"  请求体: {kwargs.get('json', 'None')}")
            try:
                error_detail = response.json()
                print(f"  错误响应: {error_detail}")
            except:
                print(f"  错误响应: {response.text}")
        
        response.raise_for_status()
        return response
    
    def get(self, endpoint: str, params: Dict[str, Any] = None, timeout: int = None) -> Dict[str, Any]:
        """GET请求"""
        response = self._request("GET", endpoint, params=params, timeout=timeout)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def post(self, endpoint: str, json: Dict[str, Any] = None, timeout: int = None) -> Dict[str, Any]:
        """POST请求"""
        response = self._request("POST", endpoint, json=json, timeout=timeout)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def put(self, endpoint: str, json: Dict[str, Any] = None, timeout: int = None) -> Dict[str, Any]:
        """PUT请求"""
        response = self._request("PUT", endpoint, json=json, timeout=timeout)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def delete(self, endpoint: str, timeout: int = None) -> Dict[str, Any]:
        """DELETE请求"""
        response = self._request("DELETE", endpoint, timeout=timeout)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    # ==================== 认证相关API ====================
    
    def login(self, username: str, password: str) -> Dict[str, Any]:
        """用户登录"""
        return self.post(
            "/auth/login",
            json={"username": username, "password": password}
        )
    
    def logout(self) -> Dict[str, Any]:
        """用户登出"""
        return self.post("/auth/logout")
    
    def register(self, username: str, password: str, full_name: str = None) -> Dict[str, Any]:
        """用户注册"""
        data = {"username": username, "password": password}
        if full_name:
            data["full_name"] = full_name
            
        return self.post("/auth/register", json=data)
    
    def check_auth(self) -> Dict[str, Any]:
        """检查认证状态"""
        return self.get("/auth/check")
    
    def get_current_user(self) -> Dict[str, Any]:
        """获取当前用户信息"""
        return self.get("/auth/me")

    # ==================== 配置相关API ====================
    
    def get_available_modes(self) -> Dict[str, List[str]]:
        """获取可用的OCR和Grader模式"""
        return self.get("/config/modes")

    # ==================== 用户管理API ====================
    
    def list_users(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """获取用户列表"""
        params = {"active_only": active_only}
        result = self.get("/users", params=params)
        return result.get("users", [])
    
    def get_user(self, user_id: int) -> Dict[str, Any]:
        """获取用户详情"""
        return self.get(f"/users/{user_id}")
    
    def update_user(self, user_id: int, **updates) -> Dict[str, Any]:
        """更新用户信息"""
        return self.put(f"/users/{user_id}", json=updates)
    
    def delete_user(self, user_id: int) -> Dict[str, Any]:
        """删除用户"""
        return self.delete(f"/users/{user_id}")
    
    def get_user_grading_history(self, user_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        """获取用户阅卷历史"""
        params = {"limit": limit}
        result = self.get(f"/users/{user_id}/grading-history", params=params)
        # 处理后端返回的列表格式：{"history": [...]}
        if isinstance(result, dict) and "history" in result:
            return result["history"]
        elif isinstance(result, list):
            return result
        else:
            return []
    
    # ==================== 核心业务API ====================
    
    def ocr(
        self,
        img_bytes: bytes,
        *,
        mode: str = "local",
        question_type: str | None = None,
        timeout: int = None,
    ) -> str:
        b64 = bytes_to_base64(img_bytes)
        payload = {
            "image_b64": b64,
            "mode": mode,
            "question_type": question_type,
        }
        result = self.post("/ocr/", json=payload, timeout=timeout or self.timeout)
        return result["text"]
    
    def ocr_by_ids(
        self,
        exam_id: str,
        student_id: int,
        question_id: int,
        timeout: int = None
    ) -> Dict[str, Any]:
        """通过ID调用OCR识别，返回识别文本和图片URL"""
        endpoint = f"/ocr/{exam_id}/{student_id}/{question_id}"
        return self.post(endpoint, timeout=timeout)
    
    def grade(
        self,
        *,
        exam_id: str,
        answers: List[Dict[str, Any]],
        mode: str = "local",
    ) -> List[Dict[str, Any]]:
        """智能评分"""
        payload = {
            "exam_id": exam_id,
            "answers": answers,
            "mode": mode,
        }        
        result = self.post("/grade/", json=payload)
        return result["results"]
    
    def get_single_result_by_ids(self, exam_id: str, student_id: int, question_id: int) -> Dict[str, Any]:
        """获取学生单个题目结果"""
        return self.get(f"/results/{exam_id}/{student_id}/{question_id}")
    
    def get_results_by_students(self, exam_id: str, student_id: int) -> list:
        """获取学生所有题目的结果"""
        result = self.get(f"/results/{exam_id}/students/{student_id}")
        return result.get("results", [])

    def get_results_by_questions(self, exam_id: str, question_id: int, page: int = 1, page_size: int = 50, score: Optional[float] = None, text_filter: Optional[str] = None) -> Dict[str, Any]:
        """分页获取单个题目的所有学生作答"""
        params = {"page": page, "page_size": page_size}
        if score is not None:
            params["score"] = score
        if text_filter:
            params["text_filter"] = text_filter
        return self.get(f"/results/{exam_id}/questions/{question_id}", params=params)

    def get_results_by_comparison(
        self,
        exam_id: str,
        comparison_type: Optional[str] = None,
        compare_flags: Optional[List[int]] = None,
        question_ids: Optional[List[int]] = None,
        secret_codes: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 20
    ) -> Dict[str, Any]:
        """
        根据质检对比筛选条件获取学生结果数据
        
        Args:
            exam_id: 试卷ID
            comparison_type: 对比类型 'total'(总分) | 'item'(逐题)
            compare_flags: 对比结果标志列表 [0,1,2,3,4,5] (0=不一致, 1=一致, 2=阈值内, 3=异常, 4=高质量, 5=奖励分)
            question_ids: 题目ID列表
            secret_codes: 学生密号列表
            page: 页码（从1开始）
            page_size: 每页条数
        """
        # 构建符合后端期望的嵌套格式
        filters = {
            "comparison_type": comparison_type,
            "compare_flags": compare_flags,
            "question_ids": question_ids,
            "secret_codes": secret_codes
        }
        
        payload = {
            "filters": filters,
            "page": page,
            "page_size": page_size
        }
        return self.post(f"/results/by-comparison/{exam_id}", json=payload)

    def get_student_manual_score(self, exam_id: str, secret_code: str, question_id: int) -> Optional[float]:
        """获取学生题目人工分数"""
        result = self.get(f"/results/manual-score/{exam_id}/{secret_code}/{question_id}")
        return result.get("manual_score")
    
    def upsert_ocr_result(
        self,
        exam_id: str,
        student_id: int,
        question_id: int,
        text: str,
        user_id: int = None
    ) -> Dict[str, Any]:
        """[PUT] 初始识别后，将OCR文本写入数据库"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "question_id": question_id,
            "text": text,
        }
        if user_id is not None:
            payload["user_id"] = user_id
            
        return self.put("/ocr/", json=payload)

    def upsert_grade_result(
        self,
        *,
        exam_id: str,
        student_id: int,
        answers: List[Dict[str, Any]],
        user_id: int = None,
        skip_history: bool = False,
    ) -> List[Dict[str, Any]]:
        """[PUT] 初始评分后，将结果写入数据库"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "answers": answers,
            "skip_history": skip_history,
        }
        if user_id is not None:
            payload["user_id"] = user_id
            
        result = self.put("/grade/", json=payload)
        return result["results"]

    def update_student_total_score(self, exam_id: str, student_id: int) -> Dict[str, Any]:
        """更新学生总分"""
        return self.post(f"/students/update-score/{exam_id}/{student_id}")
    
    def get_exam_paper(self, exam_id: str):
        """获取试卷对象（包含题目信息）- 通过HTTP API"""
        return self.get(f"/exams/{exam_id}")  # 返回字典格式的试卷数据

    def record_ocr(
        self, 
        exam_id: str, 
        student_id: int, 
        question_id: int, 
        text: str, 
        user_id: int = None
    ) -> Dict[str, Any]:
        """更新OCR识别文本并记录操作历史"""
        payload = {"recognized_text": text}
        if user_id is not None:
            payload["user_id"] = user_id
        
        # 注意：这个端点使用PATCH方法，但我们的api_client没有patch方法，所以暂时用_request
        response = self._request(
            "PATCH", 
            f"/results/ocr/{exam_id}/{student_id}/{question_id}",
            json=payload
        )
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def record_grade(
        self, 
        exam_id: str, 
        student_id: int, 
        question_id: int, 
        score: float, 
        grader_comment: str = None,
        user_id: int = None
    ) -> Dict[str, Any]:
        """更新评分结果并记录历史"""
        payload = {"score": score}
        if grader_comment is not None:
            payload["grader_comment"] = grader_comment
        if user_id is not None:
            payload["user_id"] = user_id
        
        # 注意：这个端点使用PATCH方法，但我们的api_client没有patch方法，所以暂时用_request
        response = self._request(
            "PATCH", 
            f"/results/grade/{exam_id}/{student_id}/{question_id}",
            json=payload
        )
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def list_exams(self) -> List[Dict[str, Any]]:
        """获取试卷列表"""
        result = self.get("/exams/")
        return result.get("exams", [])
    
    def get_exam_detail(self, exam_id: str) -> Dict[str, Any]:
        """获取试卷详情"""
        return self.get(f"/exams/{exam_id}")
    
    def get_exam_info(self, exam_id: str) -> Dict[str, Any]:
        """获取考试基本信息（名称等）"""
        try:
            return self.get(f"/exams/{exam_id}")
        except Exception:
            return {"name": exam_id}
    
    def get_student_info(self, student_id: int) -> Dict[str, Any]:
        """获取学生基本信息（密号等）"""
        try:
            return self.get(f"/students/info/{student_id}")
        except Exception:
            return {"secret_code": str(student_id)}
    
    def list_students(self, exam_id: str, *, limit: int | None = None) -> List[Dict[str, Any]]:
        """获取学生列表"""
        params = {"limit": limit} if limit is not None else None
        result = self.get(f"/students/{exam_id}", params=params)
        return result.get("students", [])

    def get_display_student(self, exam_id: str) -> Optional[Dict[str, Any]]:
        """获取用于UI展示的第一个学生"""
        try:
            return self.get(f"/students/display/{exam_id}")
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                return None
            raise
    

    def assign_image(self, exam_id: str, student_id: int, question_id: int, is_original: bool = False) -> Optional[str]:
        """为指定题目分配图片路径"""
        payload = {
            "exam_id": exam_id,
            "student_id": student_id,
            "question_id": question_id,
            "is_original": is_original,
        }
        result = self.post("/images/assign-image", json=payload)
        return result.get("url")


    def batch_ocr_recognition(
        self,
        *,
        exam_id: str,
        mode: str = "local",
        user_id: int = None,
        question_id: int = None,
        timeout: int = None,
    ) -> Dict[str, Any]:
        """
        批量处理指定考试的所有未识别图片（串行识别）。
        长任务，支持自定义timeout。
        该方法会调用后端/ocr/batch接口，自动按图片分组识别，并将结果写入数据库。

        Args:
            exam_id (str): 考试ID
            mode (str): 识别模式，默认"local"
            user_id (int, 可选): 操作用户ID，用于记录历史
            question_id (int, 可选): 题目ID筛选参数，如果提供则只处理该题目的未识别图片
        Returns:
            Dict[str, Any]: 批量处理结果，包含成功/失败统计和详细结果
        Raises:
            requests.HTTPError: 网络或后端异常时抛出
        """
        payload = {
            "exam_id": exam_id,
            "mode": mode,
            "user_id": user_id,
            "question_id": question_id,
        }
        return self.post("/ocr/batch", json=payload, timeout=timeout or self.long_timeout)
    
    def batch_grade(
        self,
        *,
        exam_id: str,
        mode: str = "local",
        user_id: int = None,
        question_id: int = None,
        use_multi_agent: bool = False,
        timeout: int = None,
    ) -> Dict[str, Any]:
        """
        批量处理指定考试的所有未评分数据（并发评分）。
        长任务，支持自定义timeout。
        该方法会调用后端/grade/batch接口，自动按题目分组并发评分，并将结果写入数据库。

        Args:
            exam_id (str): 考试ID
            mode (str): 评分模式，默认"local"
            user_id (int, 可选): 操作用户ID，用于记录历史
            question_id (int, 可选): 题目ID筛选参数，如果提供则只处理该题目的未评分数据
            use_multi_agent (bool, 可选): 是否启用多智能体深度阅卷
        Returns:
            Dict[str, Any]: 批量处理结果，包含成功/失败统计和详细结果
        Raises:
            requests.HTTPError: 网络或后端异常时抛出
        """
        payload = {
            "exam_id": exam_id,
            "mode": mode,
            "user_id": user_id,
            "question_id": question_id,
            "use_multi_agent": use_multi_agent,
        }
        return self.post("/grade/batch", json=payload, timeout=timeout or self.long_timeout)

    def create_exam(self, exam_paper: "ExamPaper", img_root_path: Optional[str] = None) -> Dict[str, Any]:
        """创建或更新试卷"""
        payload = {
            "exam_paper": exam_paper.dict() if hasattr(exam_paper, "dict") else exam_paper,
            "img_root_path": img_root_path,
        }
        return self.post("/exams/", json=payload)

    def update_question_answer(self, exam_id: str, question_id: int, answer: str, explanation: str = None) -> Dict[str, Any]:
        """更新试卷题目的标准答案和解析"""
        payload = {
            "answer": answer
        }
        if explanation is not None:
            payload["explanation"] = explanation
        return self.put(f"/exams/{exam_id}/questions/{question_id}/answer", json=payload)

    def batch_update_answers(self, exam_id: str, answers: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        批量更新试卷题目的标准答案和解析
        
        Args:
            exam_id: 试卷ID
            answers: 答案列表，每个字典应包含：
                - question_id (int): 题目ID，必需
                - answer (str): 标准答案内容，必需
                - explanation (str, optional): 解析内容，可选
                
        Returns:
            Dict[str, Any]: 包含更新结果的响应
            
        Example:
            answers = [
                {
                    "question_id": 1,
                    "answer": "这是标准答案",
                    "explanation": "这是解析内容"
                },
                {
                    "question_id": 2,
                    "answer": "另一个答案"
                    # explanation 可选，不提供则不更新解析
                }
            ]
        """
        # 验证answers格式
        for i, answer_data in enumerate(answers):
            if not isinstance(answer_data, dict):
                raise ValueError(f"answers[{i}] 必须是字典类型")
            if "question_id" not in answer_data:
                raise ValueError(f"answers[{i}] 缺少必需的 question_id 字段")
            if "answer" not in answer_data:
                raise ValueError(f"answers[{i}] 缺少必需的 answer 字段")
        
        payload = {
            "answers": answers
        }
        return self.put(f"/exams/{exam_id}/answers/batch", json=payload)

    # ==================== 统计信息API ====================
    
    def get_system_overview(self) -> Dict[str, Any]:
        """获取系统概览统计"""
        return self.get("/stats/overview")

    
    def get_exam_stats(self, exam_id: str) -> Dict[str, Any]:
        """获取试卷统计信息"""
        return self.get(f"/stats/exam/{exam_id}")
    
    def get_grading_status(self, exam_id: str) -> Dict[str, Any]:
        """获取试卷阅卷情况统计"""
        return self.get(f"/stats/grading-status/{exam_id}")
    
    def get_student_completion_status(self, exam_id: str, student_id: int) -> Dict[str, Any]:
        """获取学生完成状态"""
        return self.get(f"/students/completion-status/{exam_id}/{student_id}")
    
    def get_students_by_score_range(self, exam_id: str, min_score: float, max_score: float, offset: int = 0, limit: int = 20) -> dict:
        """获取分数区间学生明细，支持分页"""
        params = {
            "min_score": min_score,
            "max_score": max_score,
            "offset": offset,
            "limit": limit
        }
        return self.get(f"/stats/students-by-score-range/{exam_id}", params=params)
    
    
    def get_quality_comparison_global_stats(self, exam_id: str,  compare_flag: Optional[int] = None, question_id: Optional[int] = None, custom_threshold: Optional[float] = None) -> Dict[str, Any]:
        """
        获取质量对比全局统计信息
        
        Args:
            exam_id: 试卷ID
            compare_flag: 可选的对比标志筛选 (0-5)
            question_id: 可选的题目ID筛选
            
        Returns:
            dict: 全局统计数据，包含详细的统计结构
        """
        params = {}
        if compare_flag is not None:
            params["compare_flag"] = compare_flag
        if question_id is not None:
            params["question_id"] = question_id
        if custom_threshold is not None:
            params["custom_threshold"] = custom_threshold
            
        response = self.get(f"/stats/quality-comparison-global-stats/{exam_id}", params=params)
        # 提取global_stats字段，保持与UI层期望的数据结构一致
        if isinstance(response, dict) and "data" in response:
            return response["data"].get("global_stats", {})
        return response.get("global_stats", {}) if isinstance(response, dict) else {}
    
    def get_quality_comparison_data_only(
        self,
        exam_id: str,
        comparison_type: Optional[str] = None,
        compare_flags: Optional[List[int]] = None,
        question_ids: Optional[List[int]] = None,
        secret_codes: Optional[List[str]] = None,
        page: int = 1,
        page_size: int = 20,
        order_by: str = "secret_code",
        order_desc: bool = False,
        custom_threshold: Optional[float] = None
    ) -> Dict[str, Any]:
        """获取质检对比数据（轻量级，跳过全局统计）"""
        # 构建请求体（与get_quality_comparison相同）
        query_data = {
            "page": page,
            "page_size": page_size,
            "order_by": order_by,
            "order_desc": order_desc
        }
        
        # 构建筛选条件，总是包含filters字段
        filters = {}
        if comparison_type is not None:
            filters["comparison_type"] = comparison_type
        if compare_flags is not None:
            filters["compare_flags"] = compare_flags
        if question_ids is not None:
            filters["question_ids"] = question_ids
        if secret_codes is not None:
            filters["secret_codes"] = secret_codes
        if custom_threshold is not None:
            filters["custom_threshold"] = custom_threshold
            
        # 总是添加filters字段，即使为空
        query_data["filters"] = filters if filters else None
        query_data["skip_global_stats"] = True  # 标记跳过全局统计
        
        return self.post(f"/stats/quality-comparison/{exam_id}", json=query_data)

    def clear_mismatched_data(
        self,
        exam_id: str,
        question_id: Optional[int] = None,
        compare_flag: Optional[int] = None,
        clear_recognition: bool = False,
        custom_threshold: Optional[float] = None
    ) -> Dict[str, Any]:
        """清空质量对比中不一致的数据"""
        # 注意：该后端端点参数为查询参数，POST JSON 会被忽略
        params = {}
        if question_id is not None:
            params["question_id"] = question_id
        if compare_flag is not None:
            params["compare_flag"] = compare_flag
        if clear_recognition:
            params["clear_recognition"] = str(bool(clear_recognition)).lower()
        if custom_threshold is not None:
            params["custom_threshold"] = custom_threshold

        response = self._request(
            "POST",
            f"/stats/quality-comparison/{exam_id}/clear-mismatched",
            params=params,
        )
        result = response.json()
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
          
    def clear_by_question_and_score(
        self,
        exam_id: str,
        question_id: int,
        score: float,
        clear_recognition: bool = False
    ) -> Dict[str, Any]:
        """按题号与分数清理评分/识别结果"""
        params = {
            "question_id": question_id,
            "score": score,
        }
        if clear_recognition:
            params["clear_recognition"] = str(bool(clear_recognition)).lower()
        response = self._request(
            "POST",
            f"/stats/clear-by-question-score/{exam_id}",
            params=params,
        )
        result = response.json()
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
          
    def export_quality_comparison(
        self,
        *,
        exam_id: str,
        comparison_type: Optional[str] = None,
        export_scope: str = "anomaly",
        compare_flags: Optional[List[int]] = None,
        question_ids: Optional[List[int]] = None,
        secret_codes: Optional[List[str]] = None,
        export_format: str = "xlsx",
        include_comment: bool = False,
        timeout: int = None,
    ) -> Dict[str, Any]:
        """
        导出质量对比数据（文件下载）。
        返回字节内容与建议文件名，由上层UI通过下载控件保存。
        """
        # 组装请求体：与分页接口相同的查询结构
        query_data = {
            "page": 1,
            "page_size": 1,  # 导出不依赖分页，服务端忽略
            "order_by": "secret_code",
            "order_desc": False,
            "filters": {
                "comparison_type": comparison_type,
                "compare_flags": compare_flags,
                "question_ids": question_ids,
                "secret_codes": secret_codes,
            }
        }
        # 清理空filters
        if query_data["filters"] and all(v is None for v in query_data["filters"].values()):
            query_data["filters"] = None

        # 构造URL（querystring传导出格式与范围）
        endpoint = f"/stats/quality-comparison/{exam_id}/export"
        params = {
            "export_format": export_format,
            "export_scope": export_scope,
            "include_comment": include_comment,
        }
        url = f"{self.api_base.rstrip('/')}/{endpoint.lstrip('/')}"
        headers = self._get_headers()
        headers["Content-Type"] = "application/json"

        response = requests.post(
            url,
            json=query_data,
            params=params,
            headers=headers,
            timeout=timeout or self.long_timeout,
            stream=True,
        )
        response.raise_for_status()

        # 解析文件名
        cd = response.headers.get("Content-Disposition", "")
        filename = "export.bin"
        if "filename=" in cd:
            try:
                filename = cd.split("filename=")[-1].strip().strip('"')
            except Exception:
                pass

        content = response.content
        mime = response.headers.get("Content-Type", "application/octet-stream")
        return {"content": content, "filename": filename, "mime": mime}
    
    # ==================== 任务控制API ====================
    
    def get_task_status(self, task_id: str) -> Dict[str, Any]:
        """获取任务状态"""
        return self.get(f"/tasks/{task_id}", timeout=self.long_timeout)
    
    def get_task_progress(self, task_id: str) -> Dict[str, Any]:
        """获取任务进度"""
        return self.get(f"/tasks/{task_id}/progress", timeout=self.long_timeout)
    
    def cancel_task(self, task_id: str, force: bool = False) -> Dict[str, Any]:
        """取消任务"""
        params = {"force": force} if force else {}
        # DELETE方法不支持params，需要用_request方法
        response = self._request("DELETE", f"/tasks/{task_id}", params=params)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result
    
    def delete_task(self, task_id: str) -> Dict[str, Any]:
        """删除任务"""
        return self.delete(f"/tasks/{task_id}/delete")
    
    def pause_task(self, task_id: str) -> Dict[str, Any]:
        """暂停任务"""
        return self.put(f"/tasks/{task_id}/pause")
    
    def resume_task(self, task_id: str) -> Dict[str, Any]:
        """恢复任务"""
        return self.put(f"/tasks/{task_id}/resume")
    
    def list_tasks(
        self,
        status: Optional[str] = None,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """获取任务列表"""
        params = {"limit": limit, "offset": offset}
        if status:
            params["status"] = status
        if task_type:
            params["task_type"] = task_type
        return self.get("/tasks/", params=params)
    
    def get_user_tasks(self, user_id: int) -> Dict[str, Any]:
        """获取用户的任务列表"""
        return self.get(f"/users/{user_id}/tasks")
    
    def get_task_stats(self) -> Dict[str, Any]:
        """获取任务统计信息"""
        return self.get("/tasks/stats/overview")
    
    def cleanup_completed_tasks(self) -> Dict[str, Any]:
        """清理已完成的任务"""
        return self.delete("/tasks/")
    
    def cleanup_invalid_tasks(self, max_pending_time: int = 300) -> Dict[str, Any]:
        """清理无效任务"""
        params = {"max_pending_time": max_pending_time}
        # DELETE方法不支持params，需要用_request方法
        response = self._request("DELETE", "/tasks/cleanup/invalid", params=params)
        result = response.json()
        # 统一处理响应格式，支持新的BaseResponse格式
        return result.get("data", result) if isinstance(result, dict) and "data" in result else result

# 全局API客户端实例
api_client = APIClient()

# 导出API客户端实例
__all__ = ["api_client"]
