# Kimi-K2.6 知识图谱生成报错修复说明

## 问题现象

在百炼中可以使用 Kimi-K2.6，但 RAGFlow 知识图谱生成（GraphRAG）时失败，日志中出现：

```text
`Kimi-K2.6` does not exist or you do not have access to it.
LiteLLM Retried: 5 times
```

报错发生在 `rag/graphrag/general/extractor.py` 的 `_async_chat` 调用链中。GraphRAG 通过 `LLMBundle -> LiteLLMBase -> litellm.acompletion` 调用百炼/DashScope，最终由 DashScope 返回模型不存在或无权限。

## 根因

该问题不是 GraphRAG prompt 或知识图谱抽取逻辑本身的问题，而是模型名和模型参数在 LiteLLM 调用时没有完全适配 Kimi K2.6。

主要原因：

1. 百炼/DashScope 模型 ID 区分大小写，Kimi 官方 API 模型名为 `kimi-k2.6`。
2. 当前租户模型配置里保存的是 `Kimi-K2.6`，运行时原样传给 LiteLLM/DashScope，导致 DashScope 按错误模型名查找。
3. 原有 Kimi 参数兼容逻辑只覆盖了 `kimi-k2.5`，没有覆盖 `kimi-k2.6`。

## 代码变更

### 1. LiteLLM 运行时模型名规范化

文件：`rag/llm/chat_model.py`

新增 `_normalize_litellm_model_name`：

```python
def _normalize_litellm_model_name(provider: SupportedLiteLLMProvider | str | None, model_name: str) -> str:
    normalized = (model_name or "").strip()
    if provider in {SupportedLiteLLMProvider.Tongyi_Qianwen, SupportedLiteLLMProvider.Dashscope} and normalized.lower().startswith("kimi-k2"):
        return normalized.lower()
    return normalized
```

并在 `LiteLLMBase.__init__` 中使用该函数：

```python
self.model_name = f"{self.prefix}{_normalize_litellm_model_name(self.provider, model_name)}"
```

处理效果：

- 已保存为 `Kimi-K2.6` 的租户配置无需删除重配。
- 运行时会自动转成 `kimi-k2.6`。
- 结合百炼 LiteLLM provider 前缀后，实际请求模型名为 `dashscope/kimi-k2.6`。

### 2. Kimi K2.6 参数策略适配

文件：`rag/llm/chat_model.py`

原逻辑只匹配 `kimi-k2.5`：

```python
elif "kimi-k2.5" in model_name_lower:
```

已调整为同时匹配 K2.5 和 K2.6：

```python
elif "kimi-k2.5" in model_name_lower or "kimi-k2.6" in model_name_lower:
```

该分支会统一设置 Kimi K2.5/K2.6 需要的参数：

```python
sanitized_gen_conf["thinking"] = thinking
sanitized_gen_conf["temperature"] = 1.0 if thinking_enabled else 0.6
sanitized_gen_conf["top_p"] = 0.95
sanitized_gen_conf["n"] = 1
sanitized_gen_conf["presence_penalty"] = 0.0
sanitized_gen_conf["frequency_penalty"] = 0.0
```

处理效果：

- 避免 Kimi K2.6 因 temperature、top_p、n、penalty 等参数不符合固定取值要求而再次失败。
- 默认开启 thinking，除非调用方显式传入 `reasoning=False`。

### 3. 百炼模型列表同步时规范化 Kimi 名称

文件：`api/utils/bailian_model_utils.py`

新增 `_normalize_model_name`：

```python
def _normalize_model_name(name: str) -> str:
    if name.lower().startswith("kimi-k2"):
        return name.lower()
    return name
```

并在 `fetch_bailian_models` 中处理模型名：

```python
name = _normalize_model_name(_model_name(raw_model))
```

处理效果：

- 后续从百炼同步模型列表时，Kimi K2 系列会保存为小写 API 模型名。
- 降低后续新增/同步模型后再次保存为展示名大小写的风险。

## 处理逻辑总结

GraphRAG 任务启动后，会从知识库任务中读取当前聊天模型配置，并构造 `LLMBundle`。对于百炼/Tongyi-Qianwen 模型，底层会进入 `LiteLLMBase`：

1. 读取租户模型名，例如 `Kimi-K2.6`。
2. 判断 provider 是否为 `Tongyi-Qianwen` 或 `Dashscope`。
3. 如果模型名以 `kimi-k2` 开头，则统一转为小写。
4. 加上 LiteLLM provider 前缀 `dashscope/`。
5. 最终向 LiteLLM 传入 `dashscope/kimi-k2.6`。
6. 请求前进入 Kimi 参数策略分支，自动设置 K2.6 兼容参数。
7. LiteLLM 再调用百炼 DashScope OpenAI-compatible endpoint。

因此，旧配置中的 `Kimi-K2.6` 会在运行时被兼容处理，不需要手动修改数据库。

## 验证结果

已完成以下验证：

1. Python AST 语法检查通过：

```text
syntax ok
```

2. 使用项目 uv 环境做最小行为校验，确认：

```text
dashscope/kimi-k2.6
```

3. Kimi K2.6 参数策略输出符合预期：

```python
{
    "temperature": 1.0,
    "thinking": {"type": "enabled"},
    "top_p": 0.95,
    "n": 1,
    "presence_penalty": 0.0,
    "frequency_penalty": 0.0,
}
```

`ruff` 检查未完成，原因是当前 uv 环境中没有 `ruff` 可执行文件。

## 后续操作

需要重启后端服务和 task worker，使 `rag/llm/chat_model.py` 的运行时变更生效。重启后重新执行失败的知识图谱生成任务即可。

如果重启后仍然出现 `does not exist or you do not have access to it`，需要继续检查：

1. 百炼 API Key 是否为中国大陆（北京）地域。
2. 当前百炼账号是否已经开通或可访问 `kimi-k2.6`。
3. RAGFlow 中该租户绑定的是否是正确的百炼 API Key。
