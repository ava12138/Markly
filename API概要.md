# 智慧阅卷系统前端API对接文档

## 概述

本文档为Vue+TypeScript前端开发提供完整的API对接指南，基于现有的Python `api_client.py` 实现，结合FastAPI后端的数据结构。

## 基础配置

### API基础URL
```typescript
const API_BASE = 'http://localhost:8090'  // 开发环境
```

### 认证Token处理
```typescript
// 在请求头中添加认证token
const headers = {
  'Content-Type': 'application/json',
  'Authorization': `Bearer ${token}`  // 从localStorage或vuex获取
}
```

## TypeScript类型定义

### 基础类型
```typescript
// 用户信息
interface UserInfo {
  id: number
  username: string
  full_name?: string
  role: string
  is_active: boolean
  created_at?: string
}

// 登录响应
interface LoginResponse {
  access_token: string
  token_type: string  // 默认 "bearer"
  user: UserInfo
}

// 试卷信息
interface ExamInfo {
  exam_id: string
  name: string
  description?: string
  total_score: number
}

// 学生信息
interface StudentInfo {
  id: number
  secret_code: string
  total_score?: number
}

// 题目信息
interface Question {
  id: number
  content: string
  standard_answer: string
  score: number
  explanation?: string
  crop_coordinates: Record<string, any>
  question_type: 'fill_blank' | 'subjective'
  num_blanks: number
}

// 任务状态
interface TaskResponse {
  task_id: string
  status: string
  total_items: number
  completed_items: number
  success_count: number
  failed_count: number
  percentage: number
  elapsed_time: number
  estimated_remaining_time: number
  error_message?: string
  start_time: number
  end_time?: number
}

// OCR响应
interface OCRResponse {
  text: string
}

// 评分响应
interface GradeResponse {
  results: Array<{
    question_id: number
    score: number
    recognized_text?: string
    grader_comment?: string
  }>
}

// 图片信息
interface ImageInfo {
  id: number
  exam_id: string
  student_id: number
  img_type: string
  level1_dir?: string
  level2_dir?: string
  question_id?: number
  img_path: string
}

// 阅卷状态统计响应
interface GradingStatusResponse {
  exam_id: string
  exam_name: string
  total_score: number
  student_count: number
  graded_student_count: number
  grading_completion_rate: number
  avg_score: number
  max_score: number
  min_score: number
  graded_count: number
  pass_threshold: number
  pass_count: number
  pass_rate: number
  score_distribution: Array<{
    range: string
    count: number
    percentage: number
  }>
  top_students: Array<{
    secret_code: string
    total_score: number
  }>
  question_difficulty: Array<{
    question_id: number
    avg_score: number
    graded_count: number
  }>
}

// 质量对比数据响应
interface QualityComparisonResponse {
  total_comparison: Array<{
    secret_code: string
    manual_score: number
    ai_score: number
    compare_flag: number  // 0=不一致, 1=一致, 2=阈值内, 3=异常
  }>
  item_comparison: Array<{
    secret_code: string
    question_id: number
    manual_score: number
    ai_score: number
    compare_flag: number
  }>
  stats: {
    total_count: number
    match_count: number
    threshold_count: number
    mismatch_count: number
    anomaly_count: number
    match_rate: number
    threshold_rate: number
    mismatch_rate: number
    anomaly_rate: number
  }
}

// 清空不一致数据响应
interface ClearMismatchedResponse {
  exam_id: string
  affected_count: number
  message: string
  filters: {
    question_id?: number
    compare_flag?: number
    clear_recognition: boolean
  }
}

// 分数区间学生明细响应
interface StudentsByScoreRangeResponse {
  total: number
  students: Array<{
    secret_code: string
    total_score: number
  }>
}

// 学生完成状态响应
interface StudentCompletionStatusResponse {
  success: boolean
  status: {
    ocr_completed: number
    ocr_total: number
    grading_completed: number
    grading_total: number
  }
  message: string
}

// 更新学生总分响应
interface UpdateScoreResponse {
  message: string
}

// 单个题目结果响应
interface SingleResultResponse {
  exam_id: string
  student_id: number
  question_id: number
  recognized_text?: string
  score?: number
  grader_comment?: string
  created_at?: string
  updated_at?: string
}

// 学生所有题目结果响应
interface StudentResultsResponse {
  exam_id: string
  student_id: number
  results: Array<{
    question_id: number
    recognized_text?: string
    score?: number
    grader_comment?: string
  }>
}

// 更新OCR结果响应
interface UpdateOcrResponse {
  ok: boolean
  message: string
  old_text?: string
  new_text: string
}

// 更新评分结果响应
interface UpdateGradeResponse {
  ok: boolean
  message: string
  old_score?: number
  new_score: number
}

// 人工分数响应
interface ManualScoreResponse {
  manual_score?: number
}

// 任务取消响应
interface TaskCancelResponse {
  task_id: string
  status: string
  message: string
}

// 任务删除响应
interface TaskDeleteResponse {
  task_id: string
  status: string
  message: string
}

// 任务暂停响应
interface TaskPauseResponse {
  task_id: string
  status: string
  message: string
}

// 任务恢复响应
interface TaskResumeResponse {
  task_id: string
  status: string
  message: string
}

// 任务清理响应
interface TaskCleanupResponse {
  cleaned_count: number
  message: string
}

// 任务统计响应
interface TaskStatsResponse {
  total_tasks: number
  running_tasks: number
  completed_tasks: number
  failed_tasks: number
  pending_tasks: number
  cancelled_tasks: number
  avg_completion_time?: number
  success_rate: number
}
```

## API接口说明

### 1. 认证相关API

#### 用户登录
- **接口**: `POST /auth/login`
- **参数**: `{ username: string, password: string }`
- **返回**: `LoginResponse`
- **说明**: 登录成功后需要保存access_token到localStorage
- **返回数据说明**: 
  - `access_token`: 用于后续API请求的认证令牌
  - `token_type`: 令牌类型，通常为"bearer"
  - `user`: 当前登录用户的详细信息，包含用户ID、用户名、角色等

#### 用户登出
- **接口**: `POST /auth/logout`
- **说明**: 清除本地存储的token
- **返回数据说明**: 返回登出成功的消息，前端需要清除本地存储的token

#### 检查认证状态
- **接口**: `GET /auth/check`
- **返回**: `{ is_authenticated: boolean, user?: UserInfo }`
- **返回数据说明**: 
  - `is_authenticated`: 当前用户是否已认证
  - `user`: 如果已认证，返回用户信息；否则为undefined

#### 获取当前用户信息
- **接口**: `GET /auth/me`
- **返回**: `UserInfo`
- **返回数据说明**: 返回当前登录用户的完整信息，包括用户ID、用户名、全名、角色、是否激活等

### 2. 试卷管理API

#### 获取试卷列表
- **接口**: `GET /exams/`
- **返回**: `{ exams: ExamInfo[] }`
- **返回数据说明**: 
  - `exams`: 试卷列表，每个试卷包含试卷ID、名称、描述、总分等信息
  - 用于首页展示所有可用的试卷

#### 获取试卷详情
- **接口**: `GET /exams/{exam_id}`
- **返回**: `ExamInfo`
- **返回数据说明**: 返回指定试卷的详细信息，包括试卷名称、描述、总分等，用于试卷详情页面展示

#### 创建试卷
- **接口**: `POST /exams/`
- **参数**: 
  ```typescript
  {
    exam_paper: {
      exam_id: string
      name: string
      description?: string
      total_score: number
      questions: Question[]
    }
    img_root_path?: string
  }
  ```
- **返回数据说明**: 返回创建成功的消息，用于试卷管理功能

### 3. 学生管理API

#### 获取学生列表
- **接口**: `GET /students/{exam_id}?limit={limit}`
- **返回**: `{ students: StudentInfo[] }`
- **返回数据说明**: 
  - `students`: 指定试卷下的学生列表
  - 每个学生包含学生ID、密号、总分等信息
  - 用于学生管理页面展示

#### 获取学生信息
- **接口**: `GET /students/info/{student_id}`
- **返回**: `StudentInfo`
- **返回数据说明**: 返回指定学生的详细信息，包括学生ID、密号、总分等

#### 获取展示学生（第一个学生）
- **接口**: `GET /students/display/{exam_id}`
- **返回**: `StudentInfo | null`
- **返回数据说明**: 返回试卷下的第一个学生信息，用于试卷预览或默认展示

#### 获取学生完成状态
- **接口**: `GET /students/completion-status/{exam_id}/{student_id}`
- **返回**: `StudentCompletionStatusResponse`
- **返回数据说明**: 
  - `status`: 包含OCR完成数量和总数、评分完成数量和总数
  - 用于显示学生的处理进度

#### 更新学生总分
- **接口**: `POST /students/update-score/{exam_id}/{student_id}`
- **返回**: `UpdateScoreResponse`
- **返回数据说明**: 返回更新成功的消息，用于重新计算学生总分

### 4. 图片管理API

#### 获取图片列表
- **接口**: `GET /images/{exam_id}`
- **返回**: `{ images: ImageInfo[] }`
- **返回数据说明**: 
  - `images`: 试卷下的所有图片信息
  - 每个图片包含图片ID、试卷ID、学生ID、图片类型、路径等
  - 用于图片管理和预览

#### 分配图片路径
- **接口**: `POST /images/assign-image`
- **参数**: `{ exam_id: string, student_id: number, question_id: number }`
- **返回**: `{ path?: string }`
- **返回数据说明**: 返回分配到的图片路径，用于图片与题目的关联

#### 获取未识别图片
- **接口**: `GET /images/unrecognized/{exam_id}`
- **返回**: `{ images: ImageInfo[] }`
- **返回数据说明**: 返回尚未进行OCR识别的图片列表，用于批量处理

### 5. OCR识别API

#### 单张图片OCR
- **接口**: `POST /ocr/`
- **参数**: 
  ```typescript
  {
    image_b64: string
    mode: 'local' | 'api'
    question_type?: string
  }
  ```
- **返回**: `OCRResponse`
- **返回数据说明**: 
  - `text`: 识别出的文本内容
  - 用于单张图片的文字识别

#### 批量OCR识别
- **接口**: `POST /ocr/batch`
- **参数**: `{ exam_id: string, mode: 'local' | 'api', user_id?: number }`
- **返回**: `TaskResponse`
- **返回数据说明**: 
  - 返回任务ID和初始状态
  - 用于批量处理试卷中的所有图片

### 6. 评分API

#### 单次评分
- **接口**: `POST /grade/`
- **参数**: 
  ```typescript
  {
    exam_id: string
    answers: Array<{ question_id: number, recognized_text: string }>
    mode: 'api' | 'local'
  }
  ```
- **返回**: `GradeResponse`
- **返回数据说明**: 
  - `results`: 每个题目的评分结果
  - 包含题目ID、得分、识别文本、评语等
  - 用于单次评分或测试评分功能

#### 批量评分
- **接口**: `POST /grade/batch`
- **参数**: `{ exam_id: string, mode: 'api' | 'local', user_id?: number }`
- **返回**: `TaskResponse`
- **返回数据说明**: 
  - 返回任务ID和初始状态
  - 用于批量评分所有学生的试卷

### 7. 结果管理API

#### 获取学生单个题目结果
- **接口**: `GET /results/{exam_id}/{student_id}/{question_id}`
- **返回**: `SingleResultResponse`
- **返回数据说明**: 
  - 返回指定学生指定题目的详细结果
  - 包含识别文本、得分、评语、创建和更新时间
  - 用于查看单个题目的评分详情

#### 获取学生所有题目结果
- **接口**: `GET /results/{exam_id}/{student_id}`
- **返回**: `StudentResultsResponse`
- **返回数据说明**: 
  - `results`: 该学生所有题目的结果列表
  - 用于展示学生的完整评分结果

#### 更新OCR结果
- **接口**: `PATCH /results/ocr/{exam_id}/{student_id}/{question_id}`
- **参数**: `{ recognized_text: string, user_id?: number }`
- **返回**: `UpdateOcrResponse`
- **返回数据说明**: 
  - `ok`: 更新是否成功
  - `old_text`: 原来的识别文本
  - `new_text`: 新的识别文本
  - 用于手动修正OCR识别结果

#### 更新评分结果
- **接口**: `PATCH /results/grade/{exam_id}/{student_id}/{question_id}`
- **参数**: `{ score: number, grader_comment?: string, user_id?: number }`
- **返回**: `UpdateGradeResponse`
- **返回数据说明**: 
  - `ok`: 更新是否成功
  - `old_score`: 原来的分数
  - `new_score`: 新的分数
  - 用于手动修正评分结果

#### 获取人工分数
- **接口**: `GET /results/manual-score/{exam_id}/{secret_code}/{question_id}`
- **返回**: `ManualScoreResponse`
- **返回数据说明**: 
  - `manual_score`: 人工评分的分数
  - 用于与AI评分进行对比验证

### 8. 任务管理API

#### 获取任务状态
- **接口**: `GET /tasks/{task_id}`
- **返回**: `TaskResponse`
- **返回数据说明**: 
  - `status`: 任务状态（pending/running/completed/failed/cancelled）
  - `total_items`: 总任务数
  - `completed_items`: 已完成数量
  - `percentage`: 完成百分比
  - `elapsed_time`: 已用时间
  - `estimated_remaining_time`: 预计剩余时间
  - 用于监控长时间运行的任务进度

#### 获取任务进度
- **接口**: `GET /tasks/{task_id}/progress`
- **返回**: `TaskResponse`
- **返回数据说明**: 与获取任务状态相同，专门用于进度监控

#### 取消任务
- **接口**: `DELETE /tasks/{task_id}?force={boolean}`
- **返回**: `TaskCancelResponse`
- **返回数据说明**: 
  - `status`: 任务当前状态
  - `message`: 取消结果消息
  - 用于取消正在运行的任务

#### 删除任务
- **接口**: `DELETE /tasks/{task_id}/delete`
- **返回**: `TaskDeleteResponse`
- **返回数据说明**: 
  - `status`: 删除后的状态
  - `message`: 删除结果消息
  - 用于清理已完成的任务

#### 暂停任务
- **接口**: `POST /tasks/{task_id}/pause`
- **返回**: `TaskPauseResponse`
- **返回数据说明**: 
  - `status`: 暂停后的状态
  - `message`: 暂停结果消息
  - 用于暂停正在运行的任务

#### 恢复任务
- **接口**: `POST /tasks/{task_id}/resume`
- **返回**: `TaskResumeResponse`
- **返回数据说明**: 
  - `status`: 恢复后的状态
  - `message`: 恢复结果消息
  - 用于恢复已暂停的任务

#### 获取任务列表
- **接口**: `GET /tasks/?status={status}&task_type={task_type}&limit={limit}&offset={offset}`
- **返回**: `{ tasks: TaskResponse[], total: number }`
- **返回数据说明**: 
  - `tasks`: 任务列表
  - `total`: 总任务数
  - 用于任务管理页面展示

#### 清理已完成任务
- **接口**: `DELETE /tasks/`
- **返回**: `TaskCleanupResponse`
- **返回数据说明**: 
  - `cleaned_count`: 清理的任务数量
  - `message`: 清理结果消息
  - 用于清理所有已完成的任务

#### 清理无效任务
- **接口**: `DELETE /tasks/cleanup/invalid?max_pending_time={seconds}`
- **返回**: `TaskCleanupResponse`
- **返回数据说明**: 
  - `cleaned_count`: 清理的无效任务数量
  - `message`: 清理结果消息
  - 用于清理长时间处于pending状态的任务

#### 获取任务统计
- **接口**: `GET /tasks/stats/overview`
- **返回**: `TaskStatsResponse`
- **返回数据说明**: 
  - `total_tasks`: 总任务数
  - `running_tasks`: 运行中任务数
  - `completed_tasks`: 已完成任务数
  - `failed_tasks`: 失败任务数
  - `success_rate`: 成功率
  - 用于任务统计面板展示

### 9. 统计信息API

#### 获取系统概览
- **接口**: `GET /stats/overview`
- **返回**: 包含总体统计信息和各试卷进度的数据
- **返回数据说明**: 
  - 总体统计：总试卷数、总学生数、总题目数等
  - 任务统计：OCR任务和评分任务的完成情况
  - 各试卷进度：每个试卷的OCR进度、评分进度、平均分等
  - 用于系统首页仪表板展示

#### 获取试卷统计
- **接口**: `GET /stats/exam/{exam_id}`
- **返回**: 单个试卷的详细统计信息
- **返回数据说明**: 
  - 试卷基本信息：试卷名称、学生数、题目数
  - 处理进度：OCR进度、评分进度
  - 成绩统计：平均分、最高分、最低分
  - 用于试卷详情页面的统计展示

#### 获取阅卷状态
- **接口**: `GET /stats/grading-status/{exam_id}`
- **返回**: `GradingStatusResponse`
- **返回数据说明**: 
  - `student_count`: 总学生数
  - `graded_student_count`: 已评分学生数
  - `grading_completion_rate`: 评分完成率
  - `avg_score`: 平均分
  - `max_score`: 最高分
  - `min_score`: 最低分
  - `pass_rate`: 及格率
  - `score_distribution`: 分数分布统计
  - `top_students`: 优秀学生列表
  - `question_difficulty`: 题目难度分析
  - 用于阅卷进度监控和成绩分析

#### 获取分数区间学生明细
- **接口**: `GET /stats/students-by-score-range/{exam_id}?min_score={min}&max_score={max}&offset={offset}&limit={limit}`
- **返回**: `StudentsByScoreRangeResponse`
- **返回数据说明**: 
  - `total`: 该分数区间的学生总数
  - `students`: 学生列表，包含密号和总分
  - 用于查看特定分数段的学生明细

#### 获取质量对比数据
- **接口**: `GET /stats/quality-comparison/{exam_id}`
- **返回**: `QualityComparisonResponse`
- **返回数据说明**: 
  - `total_comparison`: 总分对比数据，用于验证AI评分准确性
  - `item_comparison`: 单题对比数据，用于详细分析
  - `stats`: 统计信息，包含匹配率、不一致率等
  - 用于质量控制和AI评分验证

#### 清空不一致数据
- **接口**: `POST /stats/quality-comparison/{exam_id}/clear-mismatched`
- **参数**: `{ question_id?: number, compare_flag?: number, clear_recognition?: boolean }`
- **返回**: `ClearMismatchedResponse`
- **返回数据说明**: 
  - `affected_count`: 受影响的数据条数
  - `message`: 操作结果消息
  - `filters`: 使用的过滤条件
  - 用于清理质量对比中发现的不一致数据

## 工具函数

### 认证头处理
```typescript
function getAuthHeaders(): Record<string, string> {
  const token = localStorage.getItem('token')
  return {
    'Content-Type': 'application/json',
    ...(token && { 'Authorization': `Bearer ${token}` })
  }
}
```

### 图片转Base64
```typescript
function convertImageToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = reader.result as string
      const base64 = result.split(',')[1]
      resolve(base64)
    }
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}
```

## 使用指导

### 认证流程
1. 用户登录后保存access_token到localStorage
2. 所有需要认证的API请求都需要在请求头中包含Bearer token
3. 登出时清除本地存储的token

### 任务处理
1. 批量OCR和批量评分会返回task_id
2. 使用task_id轮询任务状态，直到任务完成或失败
3. 任务状态包括：pending、running、completed、failed、cancelled

### 错误处理
- 网络错误：检查网络连接
- 认证失败：重新登录
- 业务逻辑错误：根据返回的错误信息处理

### 数据更新
- OCR结果和评分结果支持实时更新
- 更新后需要重新获取相关数据以保持界面同步

### 统计信息
- 阅卷状态统计提供完整的试卷评分进度
- 质量对比数据用于验证AI评分准确性
- 分数分布统计用于分析学生成绩情况

## 注意事项

1. **认证处理**: 所有需要认证的API都需要在请求头中包含Bearer token
2. **错误处理**: 建议统一处理API错误，包括网络错误、认证失败、业务逻辑错误等
3. **类型安全**: 使用TypeScript类型定义确保API调用的类型安全
4. **任务监控**: 对于长时间运行的任务（如批量OCR、批量评分），使用轮询机制监控进度
5. **分页处理**: 对于大量数据的API，注意处理分页参数
6. **缓存策略**: 对于不经常变化的数据（如试卷列表），可以考虑添加缓存

## 开发建议

1. 使用Vue 3的Composition API和TypeScript
2. 创建统一的API服务类，便于管理和复用
3. 使用Pinia或Vuex管理全局状态（如用户信息、认证状态）
4. 实现统一的错误处理和加载状态管理
5. 使用Vue Router处理路由和页面导航
6. 考虑使用Axios替代fetch以获得更好的功能和错误处理
7. 实现响应式设计，适配不同屏幕尺寸
8. 添加适当的加载动画和用户反馈
