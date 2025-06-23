"""
定义智能阅卷器的抽象基类
"""
from abc import ABC, abstractmethod
from typing import List
from core.schemas import Question, GradingResult

class BaseGrader(ABC):
    """
    智能阅卷器的抽象基类 (Abstract Base Class)。
    所有具体的阅卷器都应继承此类并实现其方法。
    """

    @abstractmethod
    def grade_batch(
        self, 
        questions: List[Question], 
        student_answers: List[str]
    ) -> List[GradingResult]:
        """
        对一批题目和答案进行阅卷。

        Args:
            questions (List[Question]): 问题对象的列表。
            student_answers (List[str]): 学生作答文本的列表，与问题列表一一对应。

        Returns:
            List[GradingResult]: 包含每道题阅卷结果的列表。
        """
        pass 