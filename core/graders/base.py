"""
定义智能阅卷器的抽象基类
"""
from abc import ABC, abstractmethod
from typing import List, Tuple
from schemas import Question

class BaseGrader(ABC):
    """
    智能阅卷器的抽象基类 (Abstract Base Class)。
    所有具体的阅卷器都应继承此类并实现其方法。
    """

class BaseGrader(ABC):
    """
    智能阅卷器的抽象基类 (Abstract Base Class)。
    所有具体的阅卷器都应继承此类并实现其方法。
    """

    @abstractmethod
    def grade_single(
        self, 
        questions: List[Question], 
        student_answers: List[str],
        on_progress: callable = None
    ) -> List[Tuple[int, float, str]]:
        """
        批量阅卷
        
        Args:
            questions (List[Question]): 问题列表
            student_answers (List[str]): 学生答案列表
            on_progress (callable): 进度回调函数
            
        Returns:
            List[Tuple[int, float, str]]: 包含每道题阅卷结果的列表。
            每个元组包含: (question_id, score, rationale)
        """
        pass 