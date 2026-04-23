# Tongyi-Qianwen 百炼模型列表同步优化

## 背景

原有 Tongyi-Qianwen 模型配置依赖 `conf/llm_factories.json` 中的静态模型清单。阿里云百炼模型更新较快，静态清单容易遗漏新发布、灰度开放或账号可见的模型，用户配置 API Key 后无法直接在 RAGFlow 中选择这些模型。

## 本次调整

1. 新增 `api/utils/bailian_model_utils.py`，集中处理阿里云百炼模型列表获取和模型字段归一化。
2. 在 `api/apps/llm_app.py` 的 `set_api_key` 流程中，为 `Tongyi-Qianwen` 增加动态同步逻辑：
   - 继续先使用已有静态模型验证 API Key 是否可用，避免模型列表接口不可用时影响原有校验能力。
   - 验证通过后调用 DashScope SDK 的 `Models.list` 分页获取当前 API Key 可见的百炼模型。
   - 将 OpenAI-compatible Base URL（如 `https://dashscope.aliyuncs.com/compatible-mode/v1`）转换为 DashScope 模型列表接口使用的 API Base URL（如 `https://dashscope.aliyuncs.com/api/v1`）。
   - 对返回模型做去重，并按模型名称和返回字段推断 RAGFlow 所需的 `model_type`、`max_tokens`、`tags`、`is_tools`、`status`。
   - 将获取到的模型 upsert 到全局 `llm` 表。
   - 将获取到的模型与 RAGFlow 内置 Tongyi-Qianwen 模型清单合并去重后写入当前租户的 `tenant_llm` 表，使配置 Tongyi-Qianwen API Key 后既可以选择百炼账号可见的新模型，也保留内置的文本向量模型。
   - 租户模型批量写入时始终使用当前模型行的 `llm_name`、`model_type` 和 `max_tokens`，避免编辑单个模型时请求里的模型字段误覆盖其他模型。
3. 增加回退保护：
   - 如果百炼模型列表拉取失败、超时或返回为空，不中断保存流程。
   - 系统会记录 warning 日志，并回退到原有静态模型清单写入租户配置。

## 关键流程

```text
用户保存 Tongyi-Qianwen API Key
        |
        v
使用静态模型做 embedding/chat/rerank 可用性验证
        |
        v
验证通过后调用 DashScope Models.list 分页拉取百炼模型
        |
        v
归一化模型字段并同步 llm 表
        |
        v
合并内置 Tongyi-Qianwen 模型，保留 text-embedding-v2/v3/v4 等文本向量模型
        |
        v
按合并后的模型列表写入 tenant_llm 表
        |
        v
如果动态拉取失败，则回退到静态模型列表
```

## 涉及文件

- `api/apps/llm_app.py`
  - 在 Tongyi-Qianwen 的 API Key 保存流程中接入百炼模型动态获取。
  - 新增模型 catalog 同步和租户模型保存逻辑。
- `api/utils/bailian_model_utils.py`
  - 负责百炼模型列表分页获取、Base URL 转换、模型类型推断和 RAGFlow 模型字段归一化。
