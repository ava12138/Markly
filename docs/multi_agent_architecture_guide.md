# 多智能体阅卷系统架构与面试指南

这份文档旨在总结本项目中的多智能体（Multi-Agent）架构设计，并提供在暑期实习面试中可能遇到的相关“八股文”及项目亮点回答范例。

## 一、 系统架构总览

本项目在阅卷核心模块中，弃用了传统的单一大模型 Prompt 问答模式，转而采用了基于 **LangGraph** 构建的有向无环/循环图（DAG/Cyclic Graph）多智能体协同架构。

系统主要包含以下 5 个核心 Agent 节点：
1. **Solution Explorer (解法探索者)**：在备课阶段触发，使用长思维链（Long-CoT）探索题目的常规解法与创新解法，生成“动态解法空间”。
2. **Router Agent (路由决策者)**：接收学生答案和解法空间，负责“系统1”的快速直觉判断：
   - 如果是白卷或明显瞎写：触发 **Short-circuit Memory（短路记忆）**，直接给 0 分并结束流程。
   - 如果是简单题：路由给 Non-PRM Grader。
   - 如果是复杂主观题：路由给 PRM Grader。
   - 如果发现学生用了正确但解法库里没有的新方法：提取新解法提案（`new_solution_proposal`）。
3. **Non-PRM Grader (标准评分者)**：进行一次性快速打分，适用于客观题或极简主观题。
4. **PRM Grader (过程奖励评分者)**：基于 PRM（Process Reward Model）思想，开启“系统2”的慢思考，对学生的解答进行分步拆解、独立校验与打分。
5. **QA Agent (质量审核与反思官)**：
   - 评估最终分数的置信度。
   - **Self-Correction (自我纠错)**：如果发现 PRM Grader 的分步得分与总分矛盾，输出 `revise` 决策并附带 `feedback`，将任务打回给 PRM Grader 重做（最多允许重做 2 次）。
   - **Knowledge Accumulation (知识沉淀)**：如果置信度高且确认了 Router 提交的新解法，则将新解法持久化写入 SQLite 数据库，实现系统的自我进化。

---

## 二、 核心技术亮点 (面试包装)

### 1. 为什么用 LangGraph 而不是 LangChain/AutoGen？
- **状态可控与持久化**：阅卷是非常严肃的业务，传统的 Agent（如 ReAct 模式）存在动作不可控、容易陷入死循环的问题。LangGraph 通过显式的状态机（State Graph）和 TypedDict 管理状态，每一步的数据流转都清晰可见。
- **支持循环与打回机制**：LangGraph 原生支持 Cyclic Graph（循环图），这让我们能轻松实现 QA 到 PRM Grader 的打回重评（Reflection Loop）机制。

### 2. PRM (Process Reward Model) 思想的落地
- 传统 LLM 评分倾向于“看最终答案给分”，忽略了过程的价值。我们引入了 OpenAI 训练数学模型时使用的 PRM 思想，强制 LLM 将答案拆解为逻辑步，对每一步独立评分，最后加权。这大幅减少了主观题阅卷的幻觉。

### 3. Agent Memory 与 Short-circuit 优化
- 大模型推理成本高昂。我们设计了类似人类大脑的“系统1（快思考）+ 系统2（慢思考）”架构。通过 Router 的记忆拦截，将 20% 的无效作答直接短路，极大节省了 8 张 3090 GPU 的算力，提高了并发吞吐量。

### 4. 闭环反思 (Reflection) 与自我进化 (Self-Evolution)
- 引入了 Critic 机制（QA Agent）。它不仅做质检，还能生成 Feedback 指导 PRM 纠错。
- 实现了动态解法空间库，当发现新的自洽解法时，QA 审核通过后会自动扩充数据库。这种基于人类反馈（或高置信度自验证）的知识库动态更新，是目前业界 Agent 落地的最前沿方向之一。

---

## 三、 面试常见八股与回答话术

### Q1: 你的项目中为什么要用多智能体（Multi-Agent）？单 Agent 不行吗？
**回答范例**：
> "在复杂的阅卷场景中，单 Agent 会面临严重的『上下文注意力涣散』和『角色冲突』问题。如果我让一个 LLM 既要找解法、又要判断题型、还要分步评分和自我检查，它的 Prompt 会非常长，导致遵循指令的能力急剧下降。
> 采用 Multi-Agent 架构，我遵循了『关注点分离（SoC）』原则。Router 专职做分类和拦截，PRM 专职做分步拆解，QA 专职做挑错。每个 Agent 的 Prompt 非常聚焦，这不仅提高了准确率，还方便我针对 QA 节点单独使用能力更强的模型（如 Qwen-72B），而 Router 节点使用小模型，从而优化了整体的算力成本。"

### Q2: 你们的 QA Agent 怎么防止和 PRM Grader 陷入死循环？
**回答范例**：
> "我们在 LangGraph 的全局状态 `GradingState` 中维护了一个 `revision_count`（重试计数器）字段。
> 每次 QA 发现逻辑漏洞并决定 `decision: "revise"` 时，会将该计数器加 1，并生成明确的 `feedback`。在条件路由函数 `qa_condition` 中，我设置了硬性拦截逻辑：如果 `revision_count >= 2`，即使 QA 仍然不满意，系统也会强制结束循环，将结果标记为 `requires_human_review: True`（低置信度），交由人工兜底处理。这在保证工程健壮性的同时，实现了安全的人机协同（Human-in-the-loop）。"

### Q3: 你的系统如何处理大模型的幻觉（Hallucination）问题？
**回答范例**：
> "我们在三个层面上缓解了幻觉：
> 1. **输入层（解法空间注入）**：通过 Explorer 提前准备好该题的『动态解法空间』，在评分时作为先验知识注入给 Grader，收敛了模型的自由发散空间。
> 2. **推理层（PRM 机制）**：不让模型直接输出总分，而是强制它输出 JSON 数组，包含每一步的 `step_content`、`is_correct` 和 `score_contribution`，强迫模型进行细粒度的逻辑推导。
> 3. **验证层（Reflection 闭环）**：引入 QA 节点进行二次校验，如果发现分步得分与总分存在数学上的矛盾，会立刻将包含错误原因的 Feedback 打回给原节点进行修正。"

---
### Q4: 你在这个项目中遇到了什么困难？是如何解决的？
**回答范例**：
> "在引入多智能体之初，我发现系统的吞吐量极低。所有题目，不管是白卷还是只有两个字的无效作答，都会被强行送入 PRM Grader 进行慢思考。这浪费了大量 GPU 算力。
> 后来我阅读了关于 LLM Agent Fast-Thinking 的论文，决定在 Router 节点引入**Short-circuit Memory（短路记忆机制）**。我赋予了 Router Agent 拦截并直接给出 0 分的能力。这个改动只增加了一次很小的判别调用，但成功拦截了 20% 以上的无效试卷，使系统整体的阅卷吞吐量提升了将近三分之一，同时在 8 张 3090 上的并发调度也变得更加平滑。"

### Q5: 你刚才提到了 LangGraph，你能讲讲 LangChain 和 LangGraph 的本质区别吗？
**回答范例**：
> "LangChain 本质上是一个以链（Chain）和工具调用为核心的框架，它更适合构建简单的、单向的线性任务，或者依赖 ReAct 模式去让大模型自己决定调什么工具。但它的缺点是状态不可见，很难做复杂的流程控制。
> 而 LangGraph 是基于图论和状态机（State Machine）的。它允许我们定义明确的节点（Nodes）、边（Edges）和全局状态（State TypedDict）。这就使得构建带环的图（比如我们的 PRM 到 QA 的反思打回重做机制）变得非常自然。它提供了对复杂 Agentic Workflow 绝对的控制权，更适合落地到像阅卷这种不容出错的严肃企业级业务中。"
