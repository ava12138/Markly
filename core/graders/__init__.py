"""
评分系统核心模块

基于LangGraph的多智能体评分系统

架构：
- Non-PRM Grader: 快速标准评分
- PRM Grader: 细粒度分步评分
- QA Agent: 质量审核

使用方式：
    from core.graders import grade_with_multi_agent, perform_grade

    # 多智能体评分
    result = grade_with_multi_agent(
        question="计算 1+1=?",
        student_answer="1+1=2",
        question_type="fill_blank",
        standard_answer="2",
        max_score=10
    )

    # 统一评分入口（兼容旧API）
    results = perform_grade(questions, answers, mode="local")
"""
from __future__ import annotations

import os
import logging
from typing import List, Optional, Tuple, Any

from schemas import Question, GradeResult

logger = logging.getLogger(__name__)

# =============================================================================
# 第一部分：LangGraph 多智能体相关导出
# =============================================================================

from core.graders.multi_agent_grader import (
    GradingState,
    GradingDecision,
    create_grading_graph,
    grade_with_multi_agent,
    MultiAgentGrader,
    GradeResult as LangGraphGradeResult,
)
from db import (
    save_solution_space,
    get_solution_space,
    has_solution_space,
    delete_solution_space,
)

# =============================================================================
# 第二部分：评分器映射和统一入口
# =============================================================================

def _get_grader(mode: str):
    """
    根据mode获取对应的评分器实例

    Args:
        mode: 评分模式 ("local", "api", "vllm", "multi_agent")

    Returns:
        评分器实例
    """
    if mode == "local":
        from core.graders.local_grader import LocalGrader
        return LocalGrader()
    elif mode == "api":
        from core.graders.api_grader import APIGrader
        return APIGrader()
    elif mode in ("vllm", "multi_agent"):
        from core.graders.multi_agent_grader import MultiAgentGrader
        return MultiAgentGrader()
    elif mode == "vllm_normal":
        from core.graders.vllm_normal_grader import VLLMNormalGrader
        return VLLMNormalGrader()
    else:
        raise ValueError(f"未知的评分模式: {mode}")


GRADER_MAP = {
    "local": "LocalGrader (本地GPU)",
    "api": "APIGrader (阿里云百炼API)",
    "vllm": "MultiAgentGrader (vLLM多智能体)",
    "multi_agent": "MultiAgentGrader (vLLM多智能体)",
    "vllm_normal": "VLLMNormalGrader (vLLM普通模型)",
}


def perform_grade(
    questions: List[Question],
    answers: List[str],
    mode: str = "local",
    use_concurrent: bool = False,
    task_id: Optional[str] = None,
) -> List[GradeResult]:
    """
    统一的评分入口函数

    兼容旧API，支持三种评分模式：
    1. "local" - 本地GPU评分（LocalGrader）
    2. "api" - API评分（APIGrader，阿里云百炼）
    3. "vllm" / "multi_agent" - vLLM多智能体评分（LangGraph）

    评分策略：
    - 填空题（fill_blank）：使用正则匹配，不调用模型
    - 主观题（subjective）：根据mode调用对应评分器

    Args:
        questions: 题目列表
        answers: 学生答案列表
        mode: 评分模式
        use_concurrent: 是否使用并发（仅对local/api模式有效）
        task_id: 任务ID（用于取消检查）

    Returns:
        GradeResult列表，每个元素包含 (exam_id, student_id, question_id, score, grader_comment)
    """
    if not questions or not answers:
        return []

    if len(questions) != len(answers):
        raise ValueError(f"题目数量({len(questions)})与答案数量({len(answers)})不匹配")

    # 填空题直接用正则匹配
    fill_blank_results: List[Tuple[int, float, str]] = []
    fill_blank_indices = []
    subjective_questions: List[Question] = []
    subjective_answers: List[str] = []
    subjective_indices: List[int] = []

    for i, (q, a) in enumerate(zip(questions, answers)):
        if q.question_type == "fill_blank":
            from utils.text_utils import (
                simple_answer_match,
                is_blank_answer,
                clean_recognition_text_for_matching,
            )
            if is_blank_answer(a):
                fill_blank_results.append((q.id, 0.0, "学生未作答或答案为空"))
            else:
                cleaned = clean_recognition_text_for_matching(a, q.id)
                is_match = simple_answer_match(
                    student_answer=a,
                    standard_answer=q.standard_answer,
                    question_id=q.id,
                )
                if is_match:
                    fill_blank_results.append((q.id, q.score, "答案正确"))
                else:
                    fill_blank_results.append((q.id, 0.0, f"答案错误: {cleaned}"))
            fill_blank_indices.append(i)
        else:
            subjective_questions.append(q)
            subjective_answers.append(a)
            subjective_indices.append(i)

    # 构建结果映射
    results_map: dict = {}

    # 填空题结果
    for q_id, score, rationale in fill_blank_results:
        results_map[fill_blank_indices[fill_blank_results.index((q_id, score, rationale))]] = (
            q_id, score, rationale
        )

    # 主观题评分
    if subjective_questions:
        try:
            grader = _get_grader(mode)

            if mode in ("vllm", "multi_agent", "vllm_normal"):
                # 多智能体及普通vLLM评分
                langgraph_results = []
                for q, a in zip(subjective_questions, subjective_answers):
                    try:
                        langgraph_result = grader.grade(q, a)
                        langgraph_results.append((
                            langgraph_result.question_id,
                            langgraph_result.score,
                            langgraph_result.grader_comment,
                        ))
                    except Exception as e:
                        logger.error(f"多智能体评分失败: {e}")
                        langgraph_results.append((q.id, 0.0, f"评分失败: {e}"))

                for idx, (q_id, score, rationale) in zip(subjective_indices, langgraph_results):
                    results_map[idx] = (q_id, score, rationale)
            else:
                # 传统评分（local/api）
                if use_concurrent and hasattr(grader, "grade_batch_concurrent"):
                    grader_results = grader.grade_batch_concurrent(
                        subjective_questions,
                        subjective_answers,
                        task_id=task_id,
                    )
                else:
                    grader_results = grader.grade_single(
                        subjective_questions,
                        subjective_answers,
                        task_id=task_id,
                    )

                for idx, (q_id, score, rationale) in zip(subjective_indices, grader_results):
                    results_map[idx] = (q_id, score, rationale)

        except Exception as e:
            logger.error(f"评分器 {mode} 调用失败: {e}")
            for idx in subjective_indices:
                q = questions[idx]
                results_map[idx] = (q.id, 0.0, f"评分失败: {e}")

    # 按原始顺序返回结果
    final_results = []
    for i in range(len(questions)):
        q_id, score, rationale = results_map.get(i, (questions[i].id, 0.0, "评分异常"))
        final_results.append(GradeResult(
            exam_id="",
            student_id=0,
            question_id=q_id,
            score=score,
            grader_comment=rationale,
        ))

    return final_results


__all__ = [
    # 核心函数
    "grade_with_multi_agent",
    "create_grading_graph",
    "perform_grade",
    # 评分器映射
    "GRADER_MAP",
    # 数据类
    "GradingState",
    "GradeResult",
    # 枚举
    "GradingDecision",
    # Agent类
    "MultiAgentGrader",
    # 解法空间管理
    "save_solution_space",
    "get_solution_space",
    "has_solution_space",
    "delete_solution_space",
]
