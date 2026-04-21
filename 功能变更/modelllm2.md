# Tongyi-Qianwen 模型提供商动态获取模型列表优化

## 概述

本次优化实现了在配置阿里云百炼（Dashscope）API Key后，自动从阿里云获取所有可用模型列表并同步到数据库的功能。

## 修改文件

### 1. api/apps/llm_app.py

#### 新增常量

```python
DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
```

#### 新增函数

##### fetch_dashscope_models()

从阿里云Dashscope API获取模型列表：

```python
async def fetch_dashscope_models(api_key: str, base_url: str = None) -> list:
    """
    Fetch model list from Alibaba Cloud Dashscope (Bailian) API.
    
    Args:
        api_key: The API key for Dashscope
        base_url: Optional custom base URL (defaults to DASHSCOPE_BASE_URL)
    
    Returns:
        List of model information dictionaries
    """
```

**API端点**: `GET {base_url}/models`

**请求头**:
- `Authorization: Bearer {api_key}`
- `Content-Type: application/json`

##### classify_dashscope_model()

根据模型名称自动分类模型类型：

```python
def classify_dashscope_model(model_id: str) -> tuple:
    """
    Classify a Dashscope model based on its name.
    
    Returns:
        Tuple of (model_type, max_tokens, is_tools)
    """
```

**支持的模型类型分类**:

| 模型名称模式 | 模型类型 | max_tokens | is_tools |
|-------------|---------|------------|----------|
| text-embedding-* | EMBEDDING | 8192 | False |
| *rerank* | RERANK | 4000 | False |
| qwen-vl-*, qvq-*, *vl*, *vision* | IMAGE2TEXT | 765 | True |
| *tts*, sambert-*, cosyvoice* | TTS | 2048 | False |
| *asr*, *speech*, paraformer-*, sensevoice-* | SPEECH2TEXT | 26214400 | False |
| *ocr* | OCR | 4096 | False |
| 其他 | CHAT | 根据模型确定 | True |

**max_tokens 根据模型系列确定**:
- qwen3-max, qwen-max: 262144
- qwen3.6-plus, qwen3.5-plus, qwen-plus: 131072
- qwen3.6-flash, qwen3.5-flash, qwen-flash: 1000000
- qwen-turbo: 1000000
- qwen-long: 10000000
- qwq-*: 131072
- qwen3-* (非VL): 根据参数规模确定

##### sync_dashscope_models_to_db()

同步模型到数据库：

```python
async def sync_dashscope_models_to_db(api_key: str, base_url: str = None, factory: str = "Tongyi-Qianwen"):
    """
    Sync Dashscope models to the database.
    
    Args:
        api_key: The API key for Dashscope
        base_url: Optional custom base URL
        factory: The factory name (default: Tongyi-Qianwen)
    """
```

**同步逻辑**:
1. 调用 `fetch_dashscope_models()` 获取远程模型列表
2. 查询数据库中已存在的模型
3. 过滤掉已存在的模型
4. 对新模型进行分类并保存到 `LLM` 表

#### 修改 set_api_key() 函数

在API Key验证成功后，针对Tongyi-Qianwen工厂调用模型同步：

```python
if factory == "Tongyi-Qianwen":
    try:
        await sync_dashscope_models_to_db(req["api_key"], req.get("base_url"), factory)
    except Exception as e:
        logging.warning(f"Failed to sync Dashscope models: {e}")
```

## 工作流程

```
用户配置Tongyi-Qianwen API Key
        ↓
API Key验证（embedding/chat/rerank模型测试）
        ↓
验证成功后调用 sync_dashscope_models_to_db()
        ↓
fetch_dashscope_models() 获取远程模型列表
        ↓
classify_dashscope_model() 对每个模型进行分类
        ↓
保存新模型到数据库 LLM 表
        ↓
继续原有流程（保存TenantLLM配置）
```

## API 参考

### 阿里云百炼模型列表API

**端点**: `GET https://dashscope.aliyuncs.com/compatible-mode/v1/models`

**请求示例**:
```bash
curl -X GET "https://dashscope.aliyuncs.com/compatible-mode/v1/models" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -H "Content-Type: application/json"
```

**响应格式**:
```json
{
  "data": [
    {
      "id": "qwen-turbo",
      "object": "model",
      "created": 1234567890,
      "owned_by": "alibaba"
    },
    {
      "id": "text-embedding-v3",
      "object": "model",
      "created": 1234567890,
      "owned_by": "alibaba"
    }
  ]
}
```

## 数据库表结构

### LLM 表

| 字段 | 类型 | 说明 |
|-----|------|-----|
| fid | String | 工厂名称 (Tongyi-Qianwen) |
| llm_name | String | 模型名称 |
| tags | String | 标签 (LLM,CHAT,128K等) |
| max_tokens | Integer | 最大token数 |
| model_type | String | 模型类型 |
| is_tools | Boolean | 是否支持工具调用 |
| status | String | 状态 |

## 注意事项

1. **API Key验证**: 模型同步在API Key验证成功后执行，确保只有有效的API Key才能同步模型
2. **去重处理**: 同步时会检查数据库中已存在的模型，避免重复添加
3. **错误处理**: 模型同步失败不会影响API Key配置流程，只会记录警告日志
4. **模型分类**: 基于模型名称的模式匹配进行分类，新模型可能需要更新分类规则

## 测试方法

1. 启动后端服务
2. 在前端配置Tongyi-Qianwen的API Key
3. 检查日志确认模型同步成功
4. 在模型列表中查看新同步的模型

## 相关文件

- `api/apps/llm_app.py` - 主要修改文件
- `api/db/services/llm_service.py` - LLM数据库服务
- `api/db/services/tenant_llm_service.py` - 租户LLM配置服务
- `conf/llm_factories.json` - 静态模型配置（仍保留作为备用）