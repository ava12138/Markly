import sys
import os

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, os.pardir))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from utils.text_utils import simple_answer_match, clean_recognition_text_for_matching


def test_equivalent_equations() -> None:
    student = "-\\frac{1}{3}x + \\frac{4}{3} - y = 0"
    standard = "y=-\\frac{x}{3}+\\frac{4}{3}"
    assert simple_answer_match(student, standard, 1) is True


def test_multi_equations_last_selected() -> None:
    # 保持原有行为：多个等式时选择最后一个
    assert clean_recognition_text_for_matching("x=1, y=2", 1) == "y=2"


# --- Differential form tests ---

def test_differential_equivalents() -> None:
    std = '2xydx + (x^2 - \\sin y)dy'
    # 展开形式
    assert simple_answer_match('2xydx + x^2dy - \\sin ydy', std, 3) is True
    # 变量顺序变化
    assert simple_answer_match('2yxdx + (x^2 - \\sin y)dy', std, 3) is True
    # 项顺序变化
    assert simple_answer_match('(x^2 - \\sin y)dy + 2xydx', std, 3) is True
    # 空格和括号形式
    assert simple_answer_match('  2 x y dx +  ( x ^ 2  -   \\sin   y ) dy  ', std, 3) is True
    # LaTeX 分数
    assert simple_answer_match('2xy dx + ( \\frac{ x ^2 }{1} - \\sin y ) dy', std, 3) is True


def test_differential_non_equivalents() -> None:
    std = '2xydx + (x^2 - \\sin y)dy'
    # 错误符号
    assert simple_answer_match('2xydx + (x^2 + \\sin y)dy', std, 3) is False
    # 错变量
    assert simple_answer_match('2xydx + (x^2 - \\sin x)dy', std, 3) is False
    # 缺项
    assert simple_answer_match('2xydx + x^2dy', std, 3) is False


def test_full_differential_equation_equivalents() -> None:
    std = 'dz = 2xydx + (x^2 - \\sin y)dy'
    # 基线
    assert simple_answer_match('dz = 2xydx + (x^2 - \\sin y)dy', std, 3) is True
    # 展开与重排
    assert simple_answer_match('dz = 2xy dx + x^2 dy - \\sin y dy', std, 3) is True
    assert simple_answer_match('dz= (x^2 - \\sin y) dy + 2 y x dx', std, 3) is True
    # 变量顺序变化
    assert simple_answer_match('dz = 2yxdx + (x^2 - \\sin y)dy', std, 3) is True
    # LaTeX 分数
    assert simple_answer_match('dz = 2xy dx + ( \\frac{x^2}{1} - \\sin y ) dy', std, 3) is True


def test_full_differential_equation_non_equivalents() -> None:
    std = 'dz = 2xydx + (x^2 - \\sin y)dy'
    # 左侧微分变量不一致
    assert simple_answer_match('dx = 2xydx + (x^2 - \\sin y)dy', std, 3) is False
    # 右侧符号错误
    assert simple_answer_match('dz = 2xydx + (x^2 + \\sin y)dy', std, 3) is False
    # 右侧错变量
    assert simple_answer_match('dz = 2xydx + (x^2 - \\sin x)dy', std, 3) is False
    # 右侧缺项
    assert simple_answer_match('dz = 2xydx + x^2dy', std, 3) is False
    # 右侧出现额外微分符号（集合不同）
    assert simple_answer_match('dz = 2xydx + (x^2 - \\sin y)dy + zdz', std, 3) is False


def main() -> None:
    test_equivalent_equations()
    test_multi_equations_last_selected()
    test_differential_equivalents()
    test_differential_non_equivalents()
    test_full_differential_equation_equivalents()
    test_full_differential_equation_non_equivalents()
    print("OK: equivalence tests passed")


if __name__ == "__main__":
    main()