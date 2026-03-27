"""
多智能体评分系统核心

基于LangGraph实现的多智能体协同阅卷系统

包含5个Agent：
1. Solution Explorer - 解法空间生成（备课阶段）
2. Router Agent - 判断是否需要PRM
3. Non-PRM Grader - 快速标准评分
4. PRM Grader - 细粒度分步评分
5. QA Agent - 质量审核

流程：
START → Explorer → Router → [Non-PRM / PRM] → QA → END

使用方式：
    from core.graders import create_grading_graph, grade_with_multi_agent
"""
from __future__ import annotations

import json
import logging
import os
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, TypedDict

from dotenv import load_dotenv

load_dotenv()

from core.prompts.grading_prompts import (
    SolutionExplorerPrompts,
    RouterAgentPrompts,
    GraderPrompts,
    PRMGraderPrompts,
    QAAgentPrompts,
)
from core.vllm_client import VLLMClient
from db import get_solution_space, has_solution_space, save_solution_space

logger = logging.getLogger(__name__)


# =============================================================================
# 第一部分：状态定义
# =============================================================================

class GradingDecision(str, Enum):
    """最终决策"""
    PASS = "pass"
    REJECT = "reject"
    REVISE = "revise"


class GradingState(TypedDict, total=False):
    """
    LangGraph共享状态

    状态流转：
    1. Explorer → 生成解法空间（可持久化）
    2. Router → 判断使用哪种评分Agent
    3. Non-PRM / PRM → 执行评分
    4. QA → 置信度审核
    5. 输出 → 最终分数
    """
    # ========== 输入字段 ==========
    question_id: int
    exam_id: str
    question: str
    question_type: str
    standard_answer: str
    explanation: Optional[str]
    options: Optional[Dict[str, str]]
    max_score: float
    student_answer: str

    # ========== Explorer输出 ==========
    solution_space: List[Dict[str, Any]]

    # ========== 新解法发现 ==========
    discovered_new_solution: Optional[Dict[str, Any]]
    accept_new_solution: Optional[bool]

    # ========== Router输出 ==========
    route_decision: str
    route_reasoning: str

    # ========== Non-PRM评分结果 ==========
    non_prm_score: Optional[float]
    non_prm_rationale: Optional[str]

    # ========== PRM评分结果 ==========
    step_evaluations: List[Dict[str, Any]]
    prm_score: Optional[float]
    prm_comment: Optional[str]

    # ========== 最终结果 ==========
    final_score: Optional[float]
    final_comment: Optional[str]
    decision: str
    confidence: float
    requires_human_review: bool

    # ========== 元信息 ==========
    error_message: Optional[str]
    agent_trace: List[str]
    revision_count: int
    qa_feedback: Optional[str]


# =============================================================================
# 第二部分：Agent实现
# =============================================================================

def create_explorer_node(vllm_client: VLLMClient) -> Callable:
    """
    Solution Explorer Agent节点

    职责：备课阶段，生成动态解法空间

    解法空间会持久化到数据库，供后续复用
    """
    def explorer_node(state: GradingState) -> GradingState:
        logger.info(f"[Explorer] 开始生成解法空间: question_id={state.get('question_id')}")

        try:
            exam_id = state.get("exam_id", "")
            question_id = state.get("question_id", 0)

            # 检查数据库是否已有解法空间
            if has_solution_space(exam_id, question_id):
                existing = get_solution_space(exam_id, question_id)
                if existing:
                    state["solution_space"] = existing
                    state["agent_trace"] = state.get("agent_trace", []) + ["Explorer: 从数据库加载解法空间"]
                    logger.info("[Explorer] 解法空间已存在，直接加载")
                    return state

            # 生成新的解法空间
            messages = [
                {"role": "system", "content": SolutionExplorerPrompts.get_system_prompt()},
                {"role": "user", "content": SolutionExplorerPrompts.get_prompt(
                    question=state["question"],
                    question_type=state.get("question_type", "subjective"),
                    max_score=state.get("max_score", 10.0),
                )},
            ]

            response = vllm_client.chat(
                messages=messages,
                temperature=0.7,
                max_tokens=2048,
            )

            try:
                solution_space = json.loads(response)
                if isinstance(solution_space, dict):
                    solution_space = solution_space.get("methods", [solution_space])
            except json.JSONDecodeError:
                import re
                match = re.search(r'\[.*\]|\{.*\}', response, re.DOTALL)
                if match:
                    solution_space = json.loads(match.group())
                else:
                    solution_space = []

            state["solution_space"] = solution_space
            state["agent_trace"] = state.get("agent_trace", []) + [
                f"Explorer: 生成了{len(solution_space)}种解法"
            ]

            # 持久化到数据库
            if exam_id and question_id and solution_space:
                save_solution_space(exam_id, question_id, solution_space)

            logger.info(f"[Explorer] 解法空间生成完成: {len(solution_space)}种解法")

        except Exception as e:
            logger.error(f"[Explorer] 解法空间生成失败: {e}")
            state["error_message"] = f"Explorer失败: {str(e)}"
            state["solution_space"] = []

        return state

    return explorer_node


def create_router_node(vllm_client: VLLMClient) -> Callable:
    """
    Router Agent节点

    职责：判断是否需要启用PRM Grader

    判断依据：
    - 题目的复杂度
    - 学生答案的特点
    - 是否涉及创新解法
    """
    def router_node(state: GradingState) -> GradingState:
        logger.info(f"[Router] 开始判断路由: question_id={state.get('question_id')}")

        try:
            messages = [
                {"role": "system", "content": RouterAgentPrompts.get_system_prompt()},
                {"role": "user", "content": RouterAgentPrompts.get_prompt(
                    question=state["question"],
                    question_type=state.get("question_type", "subjective"),
                    student_answer=state.get("student_answer", ""),
                    solution_space=state.get("solution_space", []),
                )},
            ]

            response = vllm_client.chat(
                messages=messages,
                temperature=0.1,
                max_tokens=512,
            )

            try:
                result = json.loads(response)
                route_decision = result.get("route_to", "non_prm")
                route_reasoning = result.get("reasoning", "")
                new_solution_proposal = result.get("new_solution_proposal")
                score = result.get("score")
            except json.JSONDecodeError:
                route_decision = "non_prm"
                route_reasoning = "路由解析失败，默认使用快速评分"
                new_solution_proposal = None
                score = None

            state["route_decision"] = route_decision
            state["route_reasoning"] = route_reasoning
            if new_solution_proposal:
                state["discovered_new_solution"] = new_solution_proposal
                state["agent_trace"] = state.get("agent_trace", []) + [
                    f"Router: 发现新解法提案={new_solution_proposal.get('method_name', '未知')}"
                ]
                
            if route_decision == "end":
                state["final_score"] = float(score) if score is not None else 0.0
                state["final_comment"] = route_reasoning
                state["decision"] = "reject"

            state["agent_trace"] = state.get("agent_trace", []) + [
                f"Router: 决策={route_decision}, 理由={route_reasoning}"
            ]

            logger.info(f"[Router] 路由决策: {route_decision}")

        except Exception as e:
            logger.error(f"[Router] 路由判断失败: {e}")
            state["error_message"] = f"Router失败: {str(e)}"
            state["route_decision"] = "non_prm"
            state["route_reasoning"] = f"路由失败: {str(e)}"

        return state

    return router_node


def create_non_prm_grader_node(vllm_client: VLLMClient) -> Callable:
    """
    Non-PRM Grader Agent节点

    快速标准评分，适合简单题型
    """
    def non_prm_grader_node(state: GradingState) -> GradingState:
        logger.info(f"[Non-PRM Grader] 开始评分: question_id={state.get('question_id')}")

        try:
            question = type('obj', (object,), {
                'content': state["question"],
                'question_type': state.get("question_type", "subjective"),
                'standard_answer': state.get("standard_answer", ""),
                'explanation': state.get("explanation"),
                'score': state.get("max_score", 10.0),
            })()

            student_answer = state.get("student_answer", "")

            messages = [
                {"role": "system", "content": GraderPrompts.get_system_prompt()},
                {"role": "user", "content": GraderPrompts.get_prompt(question, student_answer)},
            ]

            response = vllm_client.chat(
                messages=messages,
                temperature=0.1,
                max_tokens=512,
            )

            try:
                result = json.loads(response)
                state["non_prm_score"] = float(result.get("score", 0))
                state["non_prm_rationale"] = result.get("rationale", "")
            except json.JSONDecodeError:
                state["non_prm_score"] = 0.0
                state["non_prm_rationale"] = "评分解析失败"

            state["agent_trace"] = state.get("agent_trace", []) + [
                f"Non-PRM: score={state.get('non_prm_score')}"
            ]

            logger.info(f"[Non-PRM Grader] 评分完成: {state.get('non_prm_score')}")

        except Exception as e:
            logger.error(f"[Non-PRM Grader] 评分失败: {e}")
            state["error_message"] = f"Non-PRM Grader失败: {str(e)}"
            state["non_prm_score"] = 0.0
            state["non_prm_rationale"] = f"评分出错: {str(e)}"

        return state

    return non_prm_grader_node


def create_prm_grader_node(vllm_client: VLLMClient) -> Callable:
    """
    PRM Grader Agent节点

    核心Agent！使用"慢思考"模式进行细粒度分步评分
    """
    def prm_grader_node(state: GradingState) -> GradingState:
        logger.info(f"[PRM Grader] 开始PRM分步评分: question_id={state.get('question_id')}")

        try:
            messages = [
                {"role": "system", "content": PRMGraderPrompts.get_system_prompt()},
                {"role": "user", "content": PRMGraderPrompts.get_prompt(
                    question=state["question"],
                    standard_answer=state.get("standard_answer", ""),
                    max_score=state.get("max_score", 10.0),
                    student_answer=state.get("student_answer", ""),
                    qa_feedback=state.get("qa_feedback"),
                )},
            ]

            response = vllm_client.chat(
                messages=messages,
                temperature=0.2,
                max_tokens=2048,
            )

            try:
                result = json.loads(response)
                steps = result.get("steps", [])
                total_score = float(result.get("total_score", 0))
                overall_comment = result.get("overall_comment", "")

                max_score = state.get("max_score", 10.0)
                total_score = max(0, min(max_score, total_score))

                state["step_evaluations"] = steps
                state["prm_score"] = total_score
                state["prm_comment"] = overall_comment

            except json.JSONDecodeError as e:
                logger.warning(f"[PRM Grader] JSON解析失败: {e}")
                state["prm_score"] = 0.0
                state["prm_comment"] = "PRM评分解析失败"
                state["step_evaluations"] = []

            state["agent_trace"] = state.get("agent_trace", []) + [
                f"PRM: score={state.get('prm_score')}, steps={len(state.get('step_evaluations', []))}"
            ]

            logger.info(f"[PRM Grader] PRM评分完成: {state.get('prm_score')}")

        except Exception as e:
            logger.error(f"[PRM Grader] PRM评分失败: {e}")
            state["error_message"] = f"PRM Grader失败: {str(e)}"
            state["prm_score"] = 0.0
            state["prm_comment"] = f"评分出错: {str(e)}"

        return state

    return prm_grader_node


def create_qa_node(vllm_client: VLLMClient) -> Callable:
    """
    QA Agent节点

    负责质量审核：多路采样、置信度评估、最终决策
    真正调用vLLM进行质量审核，而非简单的多数投票
    """
    def qa_node(state: GradingState) -> GradingState:
        logger.info(f"[QA] 开始质量审核: question_id={state.get('question_id')}")

        try:
            non_prm_score = state.get("non_prm_score")
            prm_score = state.get("prm_score")
            step_evaluations = state.get("step_evaluations", [])

            messages = [
                {"role": "system", "content": QAAgentPrompts.get_system_prompt()},
                {
                    "role": "user",
                    "content": QAAgentPrompts.get_prompt(
                        question_id=state.get("question_id", 0),
                        question=state.get("question", ""),
                        student_answer=state.get("student_answer", ""),
                        non_prm_score=non_prm_score if non_prm_score is not None else -1,
                        non_prm_rationale=state.get("non_prm_rationale", ""),
                        prm_score=prm_score if prm_score is not None else -1,
                        prm_comment=state.get("prm_comment", ""),
                        step_evaluations=step_evaluations,
                        discovered_new_solution=state.get("discovered_new_solution"),
                        revision_count=state.get("revision_count", 0),
                    )
                }
            ]

            try:
                response = vllm_client.chat(
                    messages=messages,
                    model="qwen3-1.7b",
                    temperature=0.3,
                    max_tokens=512,
                )

                import re
                json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
                if json_match:
                    qa_result = json.loads(json_match.group())

                    decision = qa_result.get("decision", "reject")
                    confidence = float(qa_result.get("confidence", 0.5))
                    final_score = float(qa_result.get("final_score", 0))
                    final_comment = qa_result.get("final_comment", "")
                    requires_human_review = qa_result.get("requires_human_review", True)
                    reasoning = qa_result.get("reasoning", "")
                    accept_new_solution = qa_result.get("accept_new_solution", False)
                    feedback = qa_result.get("feedback", "")

                    if decision == "revise":
                        state["revision_count"] = state.get("revision_count", 0) + 1
                        state["qa_feedback"] = feedback
                        state["decision"] = GradingDecision.REVISE.value
                        state["agent_trace"] = state.get("agent_trace", []) + [
                            f"QA: decision=revise, feedback={feedback}"
                        ]
                        logger.info(f"[QA] 打回重评: feedback={feedback}")
                    else:
                        state["confidence"] = confidence
                        state["requires_human_review"] = requires_human_review
                        state["final_score"] = final_score
                        state["final_comment"] = final_comment
                        state["decision"] = GradingDecision.PASS.value if decision == "pass" else GradingDecision.REJECT.value
                        state["accept_new_solution"] = accept_new_solution

                        state["agent_trace"] = state.get("agent_trace", []) + [
                            f"QA: decision={decision}, confidence={confidence:.2f}, reasoning={reasoning}"
                        ]

                        logger.info(f"[QA] 审核完成: decision={decision}, confidence={confidence:.2f}")
                else:
                    raise ValueError(f"无法解析QA返回的JSON: {response}")

            except Exception as e:
                logger.warning(f"[QA] vLLM调用失败，使用多数投票作为后备: {e}")
                scores = [s for s in [non_prm_score, prm_score] if s is not None and s >= 0]
                if scores:
                    final_score = sum(scores) / len(scores)
                else:
                    final_score = 0

                if non_prm_score is not None and prm_score is not None:
                    diff = abs(non_prm_score - prm_score) / state.get("max_score", 10.0)
                    confidence = max(0, 1 - diff * 2)
                else:
                    confidence = 0.5

                requires_human_review = confidence < 0.5

                state["confidence"] = confidence
                state["requires_human_review"] = requires_human_review
                state["final_score"] = final_score
                state["final_comment"] = state.get("prm_comment") or state.get("non_prm_rationale", "")
                state["decision"] = GradingDecision.REJECT.value if requires_human_review else GradingDecision.PASS.value

                state["agent_trace"] = state.get("agent_trace", []) + [
                    f"QA(fallback): decision={state['decision']}, confidence={confidence:.2f}"
                ]

        except Exception as e:
            logger.error(f"[QA] 质量审核失败: {e}")
            state["error_message"] = f"QA失败: {str(e)}"
            state["final_score"] = 0
            state["decision"] = GradingDecision.REJECT.value
            state["requires_human_review"] = True

        return state

    return qa_node


# =============================================================================
# 第三部分：路由条件函数
# =============================================================================

def router_condition(state: GradingState) -> str:
    """
    Router Agent的路由条件

    根据Router的决策，决定下一步走哪个Agent
    """
    route_decision = state.get("route_decision", "non_prm")

    if route_decision == "end":
        logger.info("[Router] 路由到 END")
        return "end"
    elif route_decision == "prm":
        logger.info("[Router] 路由到 PRM Grader")
        return "prm"
    else:
        logger.info("[Router] 路由到 Non-PRM Grader")
        return "non_prm"


def qa_condition(state: GradingState) -> str:
    """
    QA Agent的路由条件

    如果decision是revise且revision_count < 2，则路由回prm_grader，否则结束
    """
    if state.get("decision") == "revise" and state.get("revision_count", 0) < 2:
        logger.info(f"[QA] 条件满足，路由回 PRM Grader (第 {state.get('revision_count', 0)} 次重试)")
        return "prm_grader"
    else:
        logger.info("[QA] 条件满足，流程结束")
        return "end"


# =============================================================================
# 第四部分：构建LangGraph
# =============================================================================

def create_grading_graph(vllm_api_url: Optional[str] = None) -> Any:
    """
    创建完整的多智能体评分图

    架构：
    START → Explorer → Router → [Non-PRM / PRM] → QA → END
    """
    try:
        from langgraph.graph import StateGraph, END
    except ImportError:
        raise RuntimeError("请安装langgraph: pip install langgraph")

    if vllm_api_url is None:
        vllm_api_url = os.getenv("VLLM_GRADER_API_URL", "http://localhost:8001/v1")

    vllm_client = VLLMClient(api_url=vllm_api_url)

    # 创建节点
    explorer = create_explorer_node(vllm_client)
    router = create_router_node(vllm_client)
    non_prm_grader = create_non_prm_grader_node(vllm_client)
    prm_grader = create_prm_grader_node(vllm_client)
    qa = create_qa_node(vllm_client)

    # 定义图
    workflow = StateGraph(GradingState)

    # 添加节点
    workflow.add_node("explorer", explorer)
    workflow.add_node("router", router)
    workflow.add_node("non_prm_grader", non_prm_grader)
    workflow.add_node("prm_grader", prm_grader)
    workflow.add_node("qa", qa)

    # 设置入口点
    workflow.set_entry_point("explorer")

    # 添加边
    workflow.add_edge("explorer", "router")

    # Router的条件边
    workflow.add_conditional_edges(
        "router",
        router_condition,
        {
            "non_prm": "non_prm_grader",
            "prm": "prm_grader",
            "end": END,
        }
    )

    # 两个Grader都指向QA
    workflow.add_edge("non_prm_grader", "qa")
    workflow.add_edge("prm_grader", "qa")

    # QA结束或重试
    workflow.add_conditional_edges(
        "qa",
        qa_condition,
        {
            "end": END,
            "prm_grader": "prm_grader"
        }
    )

    graph = workflow.compile()
    logger.info("多智能体评分图编译完成")

    return graph


# =============================================================================
# 第五部分：便捷调用函数
# =============================================================================

def grade_with_multi_agent(
    question: str,
    student_answer: str,
    question_id: int = 0,
    exam_id: str = "",
    question_type: str = "subjective",
    standard_answer: str = "",
    explanation: Optional[str] = None,
    options: Optional[Dict[str, str]] = None,
    max_score: float = 10.0,
    vllm_api_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    使用多智能体系统进行评分

    便捷函数

    Args:
        question: 题目内容
        student_answer: 学生答案（OCR识别结果）
        question_id: 题目ID
        exam_id: 考试ID
        question_type: 题目类型
        standard_answer: 标准答案
        explanation: 答案解析
        options: 选择题选项
        max_score: 满分
        vllm_api_url: vLLM API地址

    Returns:
        评分结果字典
    """
    graph = create_grading_graph(vllm_api_url)

    initial_state: GradingState = {
        "question_id": question_id,
        "exam_id": exam_id,
        "question": question,
        "question_type": question_type,
        "standard_answer": standard_answer,
        "explanation": explanation,
        "options": options or {},
        "max_score": max_score,
        "student_answer": student_answer,
        "solution_space": [],
        "discovered_new_solution": None,
        "accept_new_solution": None,
        "route_decision": "",
        "route_reasoning": "",
        "non_prm_score": None,
        "non_prm_rationale": None,
        "step_evaluations": [],
        "prm_score": None,
        "prm_comment": None,
        "final_score": None,
        "final_comment": None,
        "decision": "",
        "confidence": 0.0,
        "requires_human_review": False,
        "discovered_new_solution": None,
        "accept_new_solution": None,
        "error_message": None,
        "agent_trace": [],
        "revision_count": 0,
        "qa_feedback": None,
    }

    result = graph.invoke(initial_state)

    return {
        "question_id": result.get("question_id"),
        "exam_id": result.get("exam_id"),
        "solution_space": result.get("solution_space", []),
        "discovered_new_solution": result.get("discovered_new_solution"),
        "accept_new_solution": result.get("accept_new_solution"),
        "route_decision": result.get("route_decision"),
        "route_reasoning": result.get("route_reasoning"),
        "final_score": result.get("final_score", 0),
        "final_comment": result.get("final_comment", ""),
        "decision": result.get("decision", ""),
        "confidence": result.get("confidence", 0),
        "requires_human_review": result.get("requires_human_review", True),
        "non_prm_score": result.get("non_prm_score"),
        "non_prm_rationale": result.get("non_prm_rationale"),
        "prm_score": result.get("prm_score"),
        "prm_comment": result.get("prm_comment"),
        "step_evaluations": result.get("step_evaluations", []),
        "discovered_new_solution": result.get("discovered_new_solution"),
        "accept_new_solution": result.get("accept_new_solution"),
        "agent_trace": result.get("agent_trace", []),
        "error_message": result.get("error_message"),
    }


# =============================================================================
# 第六部分：兼容性别名
# =============================================================================

class GradeResult:
    """兼容性别名"""
    def __init__(self, exam_id: str, student_id: int, question_id: int, score: float, grader_comment: str):
        self.exam_id = exam_id
        self.student_id = student_id
        self.question_id = question_id
        self.score = score
        self.grader_comment = grader_comment


class MultiAgentGrader:
    """兼容旧API的MultiAgentGrader"""

    def __init__(self, vllm_api_url: Optional[str] = None):
        self.vllm_api_url = vllm_api_url or os.getenv("VLLM_GRADER_API_URL", "http://localhost:8001/v1")
        self._graph = None

    @property
    def graph(self):
        if self._graph is None:
            self._graph = create_grading_graph(self.vllm_api_url)
        return self._graph

    def grade(self, question: Any, student_answer: str, **kwargs) -> GradeResult:
        result = grade_with_multi_agent(
            question=getattr(question, 'content', str(question)),
            student_answer=student_answer,
            question_id=getattr(question, 'id', 0),
            exam_id=getattr(question, 'exam_id', ''),
            question_type=getattr(question, 'question_type', 'subjective'),
            standard_answer=getattr(question, 'standard_answer', ''),
            explanation=getattr(question, 'explanation', None),
            max_score=getattr(question, 'score', 10.0),
            vllm_api_url=self.vllm_api_url,
            **kwargs
        )

        return GradeResult(
            exam_id=result.get("exam_id", ""),
            student_id=0,
            question_id=result.get("question_id", 0),
            score=result.get("final_score", 0),
            grader_comment=result.get("final_comment", ""),
        )


__all__ = [
    "GradingState",
    "GradingDecision",
    "create_grading_graph",
    "grade_with_multi_agent",
    "MultiAgentGrader",
    "GradeResult",
]