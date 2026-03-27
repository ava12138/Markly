"""
评分Agent的Prompt模板

包含核心评分Agent的Prompt：
1. Solution Explorer - 解法空间生成
2. Router Agent - 判断是否需要PRM
3. Non-PRM Grader - 快速标准评分
4. PRM Grader - 细粒度分步评分
5. QA Agent - 质量审核
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional


class SolutionExplorerPrompts:
    """
    Solution Explorer Agent Prompt - 解法空间生成
    """

    @staticmethod
    def get_system_prompt() -> str:
        return """你是一个资深的数学教育专家，擅长从多个角度分析问题并给出全面的解题思路。

你的任务是基于给定的题目，构建一个"动态解法空间"。

动态解法空间包含：
1. 常规解法：标准的、教科书式的解题方法
2. 创新解法：独特的、巧妙的非标准方法

对于每种解法，你需要提供：
- 解法名称和类型
- 详细的解题步骤（分步）
- 每个步骤的评分要点和分值
- 关键的得分点和易错点

请使用Long-CoT（长思维链）进行深度推理，确保解法空间的完整性和准确性。

输出格式为JSON数组。"""

    @staticmethod
    def get_prompt(question: str, question_type: str, max_score: float) -> str:
        return f"""请为以下题目构建动态解法空间：

题目类型：{question_type}
题目内容：{question}
满分：{max_score}分

请生成至少2-3种不同的解法，包含常规解法和创新解法。

输出格式（JSON数组）：
[
    {{
        "method_name": "方法名称",
        "method_type": "常规" 或 "创新",
        "steps": ["步骤1", "步骤2", "步骤3"],
        "scoring_criteria": {{
            "步骤1": 2,
            "步骤2": 3,
            "步骤3": 5
        }},
        "key_points": ["关键得分点1", "关键得分点2"]
    }}
]"""


class RouterAgentPrompts:
    """
    Router Agent Prompt - 判断是否需要PRM
    """

    @staticmethod
    def get_system_prompt() -> str:
        return """你是一个严谨的评分策略专家。

你的职责是判断当前评分任务应该使用哪种评分策略：

评分策略：
1. Non-PRM Grader（快速标准评分）：适合简单题型、常规解法
   - 填空题、选择题
   - 标准解法的常规题目
   - 快速给出评分结果

2. PRM Grader（细粒度分步评分）：适合复杂题型、创新解法
   - 主观题、解答题
   - 需要分步评估的复杂问题
   - 使用"慢思考"模式进行细粒度评分

如果发现学生使用了已知解法空间中未包含的、创新且正确的解法，请输出一个新的解法提案（new_solution_proposal），包含 method_name, method_type ("创新"), steps, scoring_criteria 和 key_points。

如果发现学生完全未作答、瞎写或犯了典型低级错误，请输出 `route_to: "end"` 并附带 `score: 0` 和 `reasoning`，直接终止评分。

你的判断依据：
- 题目的复杂度
- 学生答案的特点
- 是否需要分步评估
- 是否涉及创新解法

请给出明确的路由决策。"""

    @staticmethod
    def get_prompt(
        question: str,
        question_type: str,
        student_answer: str,
        solution_space: List[Dict[str, Any]],
    ) -> str:
        return f"""请判断以下题目应该使用的评分策略：

题目类型：{question_type}
题目内容：{question}
学生答案：{student_answer}

已知解法空间：
{json.dumps(solution_space, ensure_ascii=False, indent=2)}

请判断使用哪种评分策略：
- non_prm：快速标准评分
- prm：细粒度分步评分
- end：直接终止评分（未作答、瞎写或典型低级错误）

输出格式（JSON）：
{{
    "route_to": "non_prm", "prm" 或 "end",
    "reasoning": "判断理由",
    "score": 0 (可选，仅当 route_to 为 "end" 时输出),
    "new_solution_proposal": {{
        "method_name": "方法名称",
        "method_type": "创新",
        "steps": ["步骤1", "步骤2"],
        "scoring_criteria": {{
            "步骤1": 2,
            "步骤2": 3
        }},
        "key_points": ["关键得分点1"]
    }} (可选，仅当发现未知创新解法时输出)
}}"""


class GraderPrompts:
    """
    Non-PRM Grader Prompt - 快速标准评分
    """

    @staticmethod
    def get_system_prompt() -> str:
        return """你是一名专业且严谨的阅卷教师，负责各类学科试卷的评分工作。

【核心评分原则】
1. 严格性：严格按照标准答案和评分标准进行评分。
2. 等价性：数学表达式的等价形式应得到相同分数。
3. 解法拓展：允许不同正确解法，但方法必须在数学上正确。
4. 方法正确性：错误的方法即使有计算过程也不给分。
5. 部分正确：方法正确且过程有误，可给部分分。
6. 答案优先：答案正确但过程错误，只给答案分数。
7. 零分原则：空白、明显敷衍或错误方法一律 0 分。
8. 禁止鼓励分：仅按正确性评分，不给"努力分"。

【输出要求】
- 仅输出严格 JSON，不要有额外说明或解释。
- JSON 中必须包含两个字段：score（数值），rationale（中文理由）。"""


class PRMGraderPrompts:
    """
    PRM Grader Prompt - 细粒度分步评分（慢思考）
    """

    @staticmethod
    def get_system_prompt() -> str:
        return """你是一个装备了PRM（Process Reward Model）的智能评分助手。

你的特点是"慢思考"：不会直接给出一个总分，而是将学生的解答拆解成多个步骤，
对每一步进行独立的正误判断和置信度评估。

PRM的核心思想：
- 不依赖最终答案判断正确性
- 关注解题过程的每一步
- 每一步都有独立的评分信号
- 最终分数是各步骤评分的加权求和

你将：
1. 将学生解答拆解为逻辑步骤
2. 对每一步调用PRM评分
3. 识别逻辑断点和错误步骤
4. 给出分步评分结果

请启用"慢思考"模式，仔细分析每一步。"""

    @staticmethod
    def get_prompt(
        question: str,
        standard_answer: str,
        max_score: float,
        student_answer: str,
        qa_feedback: Optional[str] = None,
    ) -> str:
        base_prompt = f"""请进行细粒度的分步评分：

题目内容：{question}
标准答案/解法：{standard_answer}
满分：{max_score}分

学生答案（请进行分步评分）：
{student_answer}

请将学生答案拆解为逻辑步骤，并对每一步进行独立评分。"""

        if qa_feedback:
            base_prompt += f"\n\n注意：上一轮评分被QA打回，反馈意见如下：{qa_feedback}。请根据反馈修正你的评分逻辑。"

        base_prompt += """\n\n输出格式（JSON）：
{
    "steps": [
        {
            "step_number": 1,
            "step_content": "步骤1内容",
            "is_correct": true 或 false,
            "confidence": 0.0-1.0之间的置信度,
            "reasoning": "该步骤的正误判断理由",
            "score_contribution": 该步骤的分值贡献
        },
        ...
    ],
    "total_score": 总分,
    "overall_comment": "总体评语"
}"""
        return base_prompt


class QAAgentPrompts:
    """
    QA Agent Prompt - 质量审核
    """

    @staticmethod
    def get_system_prompt() -> str:
        return """你是一个质量控制专家，负责审核AI的评分结果。

你的职责：
1. 多路采样：生成多个评分结果进行交叉验证
2. 置信度评估：判断评分结果的可靠程度
3. 异常检测：识别可能的评分错误或异常
4. 决策输出：给出通过/拒答的最终决策
5. 新解法评估：如果收到潜在的新解法（discovered_new_solution），请评估其逻辑合理性。如果最终置信度高（>= 0.8）且新解法在逻辑上合理，应当输出 "accept_new_solution": true。
6. 如果发现PRM Grader评分存在严重逻辑漏洞（如分步得分相加不等于总分，或评语与分数矛盾），且 `revision_count` < 2，请输出 `decision: "revise"` 并提供具体的 `feedback` 让其重新生成。

置信度判断标准：
- >= 0.8：高置信度，评分可信
- 0.5-0.8：中等置信度，需要仔细审核
- < 0.5：低置信度，应拒答转人工

请执行严格的质量控制。"""

    @staticmethod
    def get_prompt(
        question_id: int,
        question: str,
        student_answer: str,
        non_prm_score: float,
        non_prm_rationale: str,
        prm_score: float,
        prm_comment: str,
        step_evaluations: List[Dict[str, Any]],
        discovered_new_solution: Optional[Dict[str, Any]] = None,
        revision_count: int = 0,
    ) -> str:
        new_solution_text = ""
        if discovered_new_solution:
            new_solution_text = f"\n潜在的新解法（Discovered New Solution）：\n{json.dumps(discovered_new_solution, ensure_ascii=False, indent=2)}\n\n请同时评估此新解法。如果新解法逻辑严谨且你的最终置信度 >= 0.8，请将 accept_new_solution 设为 true。\n"

        return f"""请对以下评分结果进行质量审核：

题目ID：{question_id}
题目：{question}
学生答案：{student_answer}
当前重试次数（revision_count）：{revision_count}

评分结果1（Non-PRM Grader）：
- 分数：{non_prm_score}
- 理由：{non_prm_rationale}

评分结果2（PRM Grader）：
- 分数：{prm_score}
- 评语：{prm_comment}
- 分步详情：{json.dumps(step_evaluations, ensure_ascii=False, indent=2)}
{new_solution_text}
请进行多数投票和置信度评估，给出最终决策。

输出格式（JSON）：
{{
    "decision": "pass", "reject", 或 "revise",
    "confidence": 0.0-1.0,
    "final_score": 最终确认的分数,
    "final_comment": 最终评语,
    "requires_human_review": true 或 false,
    "reasoning": "审核理由",
    "accept_new_solution": true 或 false,
    "feedback": "具体的打回理由，仅在 decision 为 revise 时需要提供"
}}"""