Dashboard 批量阅卷场景
一次可能处理几百名学生 × 几十题；前端并行请求过多会触发浏览器并发上限（6-10 条/域名）。
后端批量接口可以直接把多题合在一次 DB 事务内写入，减少 I/O。
统一任务调度
后端可把 /ocr/batch/ 请求丢到队列（RQ / Celery / Redis Stream），Worker 异步处理，再通过 WebSocket / SSE 推送进度。
方便后续扩展多 GPU、多机负载均衡。
成本最优
后端一次 Base64 解码 → 一次模型推理 → 避免重复加载 prompt / 模型 warmup。
省去成百上千次 HTTP/JSON 解析。
执行顺序建议
Phase-1（当天即可完成）
在 utils.backend_client.ocr_async() 新增 async 版本；
智慧阅卷.py 改为
Apply to 1_试卷录入.py
配合 ThreadPoolExecutor 包装 OCR 识别函数（Streamlit <0.27 仍是同步框架）。
Phase-2（1-2 天）
backend 新增 /ocr/batch/、/grade/batch/：
Apply to 1_试卷录入.py
Server 端循环 perform_ocr（或一次性送给 OCRService 批量推理），返回 [{q_id,text},...]。
前端 Dashboard 页面改为调用批量接口，同时轮询 /ws 获取进度。
Phase-3（后续）
引入消息队列、持久任务表；
子进程 / GPU Worker 订阅任务，推送进度；
支持断点续跑、大规模离线阅卷

---

### **2. 关于OCR后处理模块的实现**

您注意到的“qs”被识别成了“95”的问题，正是后处理模块需要解决的核心场景。当前我们的代码里确实还没有一个明确的后处理步骤，这部分是完善系统智能化的关键。

针对您举的例子（答案应为数字“95”但被识别为“qs”），我们可以这样设计和实现代码：

**设计思路：**

核心思想是**基于上下文进行针对性修正**。我们不能一刀切地进行替换，而是要判断“这道题是不是期望一个数字答案”，如果是，我们再应用数字修正规则。

1.  **判断时机**：如何判断题目期望数字？最可靠的方法不是看 `question_type`（它可能很笼统），而是直接分析**标准答案**。如果标准答案本身就是一个纯数字（如 "95"）或者一个简单的数学表达式，我们就有很强的信心认为学生的作答也应该是数字。
2.  **修正规则**：对于像 "qs" -> "95" 的转换，我们可以建立一个**“形近字”映射表**。这是基于OCR在识别手写体时，特定字母和数字容易混淆的特点。
    *   `q` 和 `9` 很像。
    *   `s` 和 `5` 很像。
    *   同理，`o`/`O` 和 `0` 很像，`l`/`I` 和 `1` 很像。

**代码实现方案（无需您现在修改，仅为阐述逻辑）：**

我们可以在 `core/` 目录下创建一个新文件 `post_processor.py`，专门负责这个任务。

```python
# core/post_processor.py

import re

# 1. 定义一个数字形近字的替换字典
NUMERIC_CONFUSION_MAP = {
    'o': '0', 'O': '0',
    'l': '1', 'I': '1',
    'z': '2', 'Z': '2',
    's': '5', 'S': '5',
    'q': '9', 'g': '9',
    # 可以根据实际bad case不断扩充
}

# 2. 创建一个修正函数
def correct_numeric_answer(raw_text: str) -> str:
    """专门修正数字答案的函数"""
    # 去除首尾的空格
    text = raw_text.strip()
    
    # 逐字进行形近字替换
    corrected_chars = [NUMERIC_CONFUSION_MAP.get(char, char) for char in text]
    corrected_text = "".join(corrected_chars)
    
    # (可选) 更激进的策略：只保留数字和点，清除所有其他噪声
    # corrected_text = re.sub(r'[^0-9.]', '', corrected_text)
    
    return corrected_text

# 3. 创建一个总的后处理入口函数
def post_process(raw_text: str, standard_answer: str) -> str:
    """
    后处理总入口，根据标准答案的类型选择不同的处理策略
    """
    # 判断标准答案是否为纯数字
    if standard_answer.strip().isdigit():
        return correct_numeric_answer(raw_text)
    
    # 未来可以增加其他类型的判断，比如选择题、公式等
    # if is_choice_question(standard_answer):
    #     return correct_choice_answer(raw_text)

    # 默认只做简单的清理
    return raw_text.strip()
```

**如何整合到现有流程中：**

我们需要在 `xm/pages/Grade_Papers.py` 里的 `run_batch_grading` 函数中，调用这个后处理模块。即在把OCR识别结果送给大模型之前，先过一遍后处理。

```python
# 在 xm/pages/Grade_Papers.py 中（示意）

from core.post_processor import post_process # 引入模块

# ... in run_batch_grading ...
for q in exam_paper.questions:
    state = get_question_state(q.id)
    raw_ocr_text = state.get("edited_ocr_text") # 获取识别文本
    
    if raw_ocr_text:
        # 在这里调用后处理！
        post_processed_text = post_process(raw_ocr_text, q.standard_answer)
        
        # 把处理后的文本送去打分
        student_answers.append(post_processed_text)
        questions_to_grade.append(q)
# ...
```

通过以上设计，我们就能精准、有效地解决您提出的OCR后处理问题，让系统变得更加“聪明”。