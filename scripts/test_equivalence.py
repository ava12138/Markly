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


def main() -> None:
    test_equivalent_equations()
    test_multi_equations_last_selected()
    print("OK: equivalence tests passed")


if __name__ == "__main__":
    main()