# Tongyi-Qianwen 动态获取模型列表优化

## 概述

本次优化实现了阿里云百炼（Tongyi-Qianwen）模型提供商的动态模型列表获取功能。用户在配置 API Key 后，系统会自动调用阿里云百炼 API 获取所有可用的模型，并同步到用户的配置中，解决了静态配置模型列表无法获取所有可用模型的问题。

## 问题背景

原有的实现方式是在 `conf/llm_factories.json` 中静态配置模型列表，这存在以下问题：

1. 模型列表更新滞后，无法及时获取阿里云百炼平台新增的模型
2. 用户无法使用阿里云百炼平台上的所有模型
3. 需要手动维护模型配置文件，维护成本高

## 解决方案

通过调用阿里云百炼的 OpenAI 兼容接口 `/v1/models`，动态获取所有可用的模型列表，并在配置 API Key 时自动同步到用户的 TenantLLM 配置中。

## 修改文件清单

### 后端修改

1. **`api/apps/llm_app.py`** - 添加了以下内容：
   - 导入 `httpx` 库用于异步 HTTP 请求
   - 定义 `TONGYI_DEFAULT_BASE_URL` 常量（阿里云百炼默认 API 地址）
   - 添加 `fetch_tongyi_models()` 函数：异步获取阿里云百炼模型列表
   - 添加 `infer_tongyi_model_type()` 函数：根据模型名称推断模型类型
   - 添加 `/tongyi_models` API 端点：获取模型列表（仅查询）
   - 添加 `/tongyi_sync_models` API 端点：同步模型到用户配置
   - 添加 `get_default_max_tokens()` 函数：根据模型名称获取默认 max_tokens

### 前端修改

2. **`web/src/utils/api.ts`** - 添加 API URL 定义：
   - `tongyi_models`: `${api_host}/llm/tongyi_models`
   - `tongyi_sync_models`: `${api_host}/llm/tongyi_sync_models`

3. **`web/src/services/user-service.ts`** - 添加 API 方法：
   - 导入新的 API URL
   - 添加 `tongyi_models` 和 `tongyi_sync_models` 方法

4. **`web/src/hooks/use-llm-request.tsx`** - 添加 React Hooks：
   - 添加 `LLMApiAction.TongyiModels` 和 `LLMApiAction.TongyiSyncModels`
   - 添加 `ITongyiModelsParams`、`ITongyiModel` 等类型定义
   - 添加 `useTongyiModels()` hook：获取模型列表
   - 添加 `useTongyiSyncModels()` hook：同步模型并刷新缓存

5. **`web/src/pages/user-setting/setting-model/hooks.tsx`** - 修改 API Key 保存逻辑：
   - 导入 `useTongyiSyncModels` 和 `LLMFactory`
   - 添加 `useSubmitTongyiSync()` hook
   - 修改 `useSubmitApiKey()` hook：在保存 Tongyi-Qianwen API Key 后自动同步模型

6. **`web/src/locales/en.ts`** - 添加英文翻译：
   - `tongyiSyncSuccess: 'Successfully synced {{count}} Tongyi-Qianwen models'`

7. **`web/src/locales/zh.ts`** - 添加中文翻译：
   - `tongyiSyncSuccess: '成功同步 {{count}} 个阿里云百炼模型'`

## API 端点说明

### `/v1/llm/tongyi_models` (POST)

获取阿里云百炼的所有可用模型列表（仅查询，不保存）。

**请求参数：**
```json
{
  "api_key": "sk-xxx",           // 必填：阿里云百炼 API Key
  "base_url": "https://..."      // 可选：API base URL，默认为阿里云百炼 OpenAI 兼容接口
}
```

**返回示例：**
```json
{
  "code": 0,
  "data": {
    "models": [
      {
        "llm_name": "qwen-max",
        "model_type": "chat",
        "available": true,
        "fid": "Tongyi-Qianwen"
      },
      ...
    ],
    "total": 50
  }
}
```

### `/v1/llm/tongyi_sync_models` (POST)

同步阿里云百炼模型到用户配置（自动保存到 TenantLLM）。

**请求参数：**
```json
{
  "api_key": "sk-xxx",           // 必填：阿里云百炼 API Key
  "base_url": "https://..."      // 可选：API base URL
}
```

**返回示例：**
```json
{
  "code": 0,
  "data": {
    "success": true,
    "sync_count": 50
  }
}
```

## 模型类型推断规则

根据模型名称中的关键字自动推断模型类型：

| 关键字 | 模型类型 |
|--------|----------|
| `embedding`, `text-embedding` | `embedding` |
| `rerank`, `gte-rerank` | `rerank` |
| `tts`, `sambert`, `speech-synthesis`, `cosyvoice` | `tts` |
| `asr`, `speech`, `audio`, `transcribe` | `speech2text` |
| `vl`, `vision`, `image`, `qwen-vl` | `image2text` |
| 其他 | `chat` |

## 默认 max_tokens 规则

根据模型名称自动设置合理的 max_tokens：

| 模型类型 | 默认 max_tokens |
|----------|-----------------|
| 长文本模型 (`long`) | 1000000 |
| 大型模型 (`turbo`, `flash`, `1m`) | 1000000 |
| 中型模型 (`plus`, `max`, `128k`, `256k`) | 131072 |
| VL 模型 (`vl`, `vision`) | 765 |
| Embedding 模型 | 8192 |
| Speech2Text 模型 | 8000 |
| TTS 模型 | 2048 |
| Rerank 模型 | 4000 |
| 默认 | 8192 |

## 使用流程

1. 用户进入模型配置页面
2. 选择 "Tongyi-Qianwen" 模型提供商
3. 输入阿里云百炼 API Key
4. 点击保存按钮
5. 系统自动调用 `/v1/models` 获取模型列表
6. 自动将所有模型同步到用户配置
7. 显示同步成功的模型数量
8. 用户可以在模型列表中看到所有阿里云百炼模型

## 技术细节

### 阿里云百炼 API 调用

使用阿里云百炼的 OpenAI 兼容接口获取模型列表：

```python
async with httpx.AsyncClient(timeout=30.0) as client:
    response = await client.get(
        "https://dashscope.aliyuncs.com/compatible-mode/v1/models",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    )
```

### 前端自动同步机制

在 `useSubmitApiKey` hook 中，检测到 Tongyi-Qianwen 时自动调用同步：

```typescript
if (savingParams.llm_factory === LLMFactory.TongYiQianWen) {
  await onTongyiSync(postBody.api_key, postBody.base_url);
}
```

## 测试验证

1. 配置阿里云百炼 API Key
2. 验证是否自动同步模型
3. 检查模型列表是否包含所有阿里云百炼模型
4. 测试各个类型模型的使用

## 注意事项

1. 需要 `httpx` 库支持（已在项目中安装）
2. API Key 验证后才会同步模型
3. 已存在的模型配置会被更新，不会重复添加
4. 模型类型根据名称自动推断，可能存在误差
5. max_tokens 根据模型类型自动设置，用户可以手动修改

## 后续优化建议

1. 支持用户自定义模型类型映射
2. 添加模型过滤功能（只同步特定类型）
3. 支持增量同步（只同步新增模型）
4. 添加模型详情展示（价格、限制等）

---

**修改日期：** 2026-04-20
**修改人：** Claude Code