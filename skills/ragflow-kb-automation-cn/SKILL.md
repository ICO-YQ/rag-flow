---
name: ragflow-kb-automation-cn
description: 自动化本地 RAGFlow 知识库导入与质量闭环。用于用户提出“按需求对文档分块、用本机 RAGFlow 执行处理/智能体流程、执行页面功能测试，并在不满足需求时自动重选分块策略和重跑，直到满足测试标准或达到停止条件”的场景。
---

# RAGFlow 知识库自动化

执行确定性闭环流程：需求解析 -> 模型匹配最优分块策略 -> 数据分块 -> RAGFlow 处理 -> 智能体处理 -> 页面/功能测试 -> 按条件重试。

## 输入契约

若信息不全，先补齐字段。使用以下 JSON 结构：

```json
{
  "task_name": "任务短名",
  "source_files": ["/abs/path/a.pdf", "/abs/path/b.docx"],
  "goal": "检索与测试要达到的效果",
  "test_spec": {
    "type": "page_function",
    "pass_criteria": ["标准1", "标准2"]
  },
  "chunk_plan": {
    "strategy": "auto|token|paragraph|semantic",
    "chunk_size": 800,
    "chunk_overlap": 120,
    "separators": ["\\n\\n", "\\n", "。", "；", ".", ";"]
  },
  "strategy_selection": {
    "mode": "model_first",
    "document_sample_ratio": 0.1,
    "candidate_strategies": ["token", "paragraph", "semantic"],
    "selection_objective": "召回质量优先|精度优先|平衡"
  },
  "limits": {
    "max_iterations": 5,
    "timeout_minutes": 60
  },
  "ragflow": {
    "base_url": "http://127.0.0.1:9380",
    "dataset_id": "可选",
    "api_key_env": "RAGFLOW_API_KEY"
  }
}
```

若用户仅给自然语言，先规范化为该输入契约，再开始执行。

## 执行流程

严格按以下顺序执行：

1. 预检查本机 RAGFlow 服务与测试环境。
2. 解析用户需求与文档类型。
3. 使用模型能力执行“策略选择”：
   - 抽样分析文档结构（标题层级、段落密度、表格/代码块比例、语言特征）。
   - 结合当前 RAGFlow 服务能力与限制（可用解析器、索引模式、延迟与资源约束）。
   - 在候选策略中选择最优分块策略与参数初值。
4. 按选定策略执行数据分块。
5. 上传或同步文件到数据集。
6. 触发 RAGFlow 解析/索引流程。
7. 在处理后数据上执行智能体任务。
8. 运行页面/功能测试工具并生成测试报告。
9. 按 `test_spec.pass_criteria` 判定通过或失败。
10. 若失败且仍有迭代预算，重选策略或调参并从步骤 3 重试。
11. 若通过，输出最佳配置、测试证据与最终报告。

## 预检查规则

首次迭代前必须完成健康检查：

- 验证 `ragflow.base_url` 可访问。
- 若接口需要认证，验证 API Key 已存在。
- 验证 `source_files` 中每个路径存在且可读。
- 验证测试工具与浏览器驱动可用。

预检查失败时，立即停止，并返回可执行的错误信息（精确到缺失字段或不可达端点）。

## 分块策略选择规则

默认采用 `strategy_selection.mode = model_first`。

策略选择必须输出：

- 文档特征摘要
- 候选策略评分（至少 2 个策略）
- 选中策略及理由
- 初始参数：`chunk_size`、`chunk_overlap`、`separators`

推荐启发式：

- 结构化强（标题清晰、段落边界稳定）优先 `paragraph`。
- 跨段语义关联强优先 `semantic`。
- 文本规整且长度均匀优先 `token`。

## 迭代策略

每次失败先判断“策略错误”还是“参数不佳”：

1. 若根因是召回断裂或语义割裂，优先切换策略。
2. 若策略正确但效果不足，按顺序微调参数：
   - 调整 `chunk_size`（上下 20%）。
   - 调整 `chunk_overlap`（上下 10%-20%）。
   - 细化 `separators` 以匹配文档语言和结构。

每次迭代必须记录：

- `iteration`
- 当前策略与参数
- 策略选择理由
- RAGFlow 任务/结果 ID
- 测试结果摘要
- 失败原因
- 下一步调整理由

## 通过/失败门禁

仅当 `test_spec.pass_criteria` 全部满足时标记为 `PASS`。

任一标准不满足即标记为 `FAIL`，并给出：

- 未通过的标准
- 观测到的行为
- 可能根因（分块策略、分块参数、解析、检索质量、智能体逻辑或测试配置）

## 输出格式

使用以下结构返回：

```markdown
## 执行摘要
- Task: ...
- Goal: ...
- Final Status: PASS|FAIL
- Iterations Used: x/y

## 策略选择结果
- 文档特征: ...
- 候选策略评分: ...
- Selected Strategy: ...
- Selection Rationale: ...

## 最优分块配置
- Strategy: ...
- Chunk Size: ...
- Chunk Overlap: ...
- Separators: ...

## 迭代日志
1. Iteration 1: ... (result)
2. Iteration 2: ... (result)

## 测试证据
- Criteria 1: pass/fail + note
- Criteria 2: pass/fail + note

## 测试报告
- 测试工具: ...
- 测试环境: ...
- 测试参数: ...
- 测试结果: ...

## 最终结论
- 若 PASS: 确认可部署配置。
- 若 FAIL: 给出下一步最高影响改动。
```

## 安全停止条件

命中任一条件立即停止：

- 达到 `max_iterations`。
- 超过 `timeout_minutes`。
- RAGFlow 持续不可用。
- 测试环境不可用。

停止时返回部分结果与精确恢复动作。

## 实施要求

- 优先幂等操作；文件校验和不变时避免重复上传。
- 保留数据集/任务 ID 以便追溯。
- 无测试证据不得宣称成功。
- 输出保持简洁且可机读。
