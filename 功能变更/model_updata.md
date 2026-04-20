# Tongyi-Qianwen 模型列表动态同步（阿里云百炼）

- 变更日期：2026-04-20
- 变更人：zhangyiqing / Claude
- 分支：dev1.0

## 1. 需求背景

RAGFlow 中 Tongyi-Qianwen（通义千问）模型提供商的可选模型列表被硬编码在
`conf/llm_factories.json` 里，无法随阿里云百炼（DashScope）上架/下架模型自动变化。
本次改造目标：**阿里云百炼（https://dashscope.aliyuncs.com）上有哪些模型，
RAGFlow 中的 Tongyi-Qianwen 就可以选择哪些模型。**

百炼提供 OpenAI 兼容接口 `GET /compatible-mode/v1/models`，调用方只需使用自己的
API Key 鉴权，返回即为该账号/地域当前可访问的全量模型清单。利用这一点，本次
在后端增加一个"拉取 + 落库"同步能力，从而让可选模型与百炼实时对齐。

## 2. 设计方案

### 2.1 核心思路

1. 新增后端接口 `POST /v1/llm/sync_factory_models`：接收 `llm_factory`、
   `api_key`、可选 `base_url`，调用百炼 `/compatible-mode/v1/models`，
   将返回的模型 upsert 进 `llm` 表（`fid=Tongyi-Qianwen`）。
2. 在 `POST /v1/llm/set_api_key` 保存 Tongyi-Qianwen 的 API Key 成功之后，
   **自动触发**一次同步；同步失败仅告警，不影响 API Key 保存。
3. 仍保留 `conf/llm_factories.json` 中原有硬编码模型清单，作为无网络/无 Key
   场景下的静态兜底，不删除任何已有模型数据。

### 2.2 模型分类规则（依据模型名推断）

百炼 `/models` 接口只返回 `id`，不返回模型类型 / 最大 tokens。故按下列规则推断：

| 条件（模型名小写包含） | model_type  | tags                         | max_tokens | is_tools |
| ----------------------| ----------- | ---------------------------- | ---------- | -------- |
| `embedding`(v3/v4)    | embedding   | TEXT EMBEDDING,8K            | 8192       | -        |
| `embedding`(其他)     | embedding   | TEXT EMBEDDING,2K            | 2048       | -        |
| `rerank`              | rerank      | RE-RANK,4K                   | 4000       | -        |
| `asr` / `paraformer` / `sensevoice` | speech2text | SPEECH2TEXT,8K | 8000       | -        |
| `sambert` / `cosyvoice` / `-tts`    | tts         | TTS           | 2048       | -        |
| 含 `vl` / `omni`（视觉）            | image2text  | LLM,CHAT,IMAGE2TEXT,… | 128000 / 256000 | true |
| 其它（Chat/LLM）      | chat        | LLM,CHAT,…K                  | 见下       | 见下     |

Chat 模型的 max_tokens 推断：
- 含 `qwen-long` / `qwen-turbo` / `qwen-flash` / `1m`：1,000,000
- 含 `qwen3-max` / `qwen3-coder`：256,000
- 含 `qwen-plus` / `qwq`：131,072
- 含 `qwen3` / `deepseek-v3` / `k2`：128,000
- 含 `deepseek-r1`：65,792
- 其它：32,768

`is_tools` 推断：Chat 类默认 `true`；名字含 `r1`（推理模型）置 `false`。

### 2.3 代码改动清单

| # | 文件 | 改动内容 |
| -- | ------------------------------ | ------------------------------------------------------------------ |
| 1 | `api/apps/llm_app.py`          | 新增 `_classify_tongyi_model`、`_fetch_bailian_models`、`_sync_tongyi_qianwen_models` 三个内部函数；新增路由 `/sync_factory_models`；在 `set_api_key` 成功分支中自动调用同步 |

说明：
- **不修改** `conf/llm_factories.json`，初次启动仍沿用硬编码清单。
- **不新增**数据库表 / 不修改现有表结构。
- **不修改**前端代码（已有 `/llm/list` 会在下一次刷新时自动反映新同步进来的模型）。

### 2.4 调用流程

```
用户在 Model Providers 页面点击 Tongyi-Qianwen → 填 API Key → 保存
   ↓
POST /v1/llm/set_api_key  (validate_request: llm_factory, api_key)
   ↓ 原有逻辑：用 key 调一次 chat/embedding/rerank 做可用性校验
   ↓ 本次新增：factory == "Tongyi-Qianwen" 且校验通过 → 后台同步
         _sync_tongyi_qianwen_models(api_key, base_url)
              │
              ├─ GET {base_url}/models                (Bearer api_key)
              ├─ 解析 data[*].id
              ├─ 逐条分类（chat/embedding/rerank/image2text/tts/speech2text）
              └─ LLMService.filter_update / save       (fid=Tongyi-Qianwen)
   ↓
前端下一次拉 /v1/llm/list 即可看到百炼账户下的全部模型
```

同时提供独立入口 `POST /v1/llm/sync_factory_models`，便于运维或定时任务手动触发。

## 3. 代码实现（详细）

### 3.1 `api/apps/llm_app.py` 改动

**新增 import：**
```python
import logging
import requests
from api.db.db_models import TenantLLM, LLM   # 原先只 import TenantLLM
```

**新增常量与辅助函数（放在路由定义前）：**
```python
BAILIAN_DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def _classify_tongyi_model(name: str):
    lname = (name or "").lower()
    # embedding
    if "embedding" in lname:
        if "v3" in lname or "v4" in lname:
            return "embedding", "TEXT EMBEDDING,8K", 8192, False
        return "embedding", "TEXT EMBEDDING,2K", 2048, False
    # rerank
    if "rerank" in lname:
        return "rerank", "RE-RANK,4K", 4000, False
    # speech2text
    if "asr" in lname or "paraformer" in lname or "sensevoice" in lname:
        return "speech2text", "SPEECH2TEXT,8K", 8000, False
    # tts
    if "sambert" in lname or "cosyvoice" in lname or lname.endswith("-tts"):
        return "tts", "TTS", 2048, False
    # image2text (vision / multimodal)
    if "-vl" in lname or "vl-" in lname or "omni" in lname:
        if "256k" in lname or "qwen3-vl-plus" in lname:
            return "image2text", "LLM,CHAT,IMAGE2TEXT,256K", 256000, True
        return "image2text", "LLM,CHAT,IMAGE2TEXT,128K", 128000, True
    # chat — infer max_tokens
    if "qwen-long" in lname or "1m" in lname or "qwen-turbo" in lname or "qwen-flash" in lname:
        max_tokens = 1000000
    elif "qwen3-max" in lname or "qwen3-coder" in lname:
        max_tokens = 256000
    elif "qwen-plus" in lname or "qwq" in lname:
        max_tokens = 131072
    elif "qwen3" in lname or "deepseek-v3" in lname or "k2" in lname:
        max_tokens = 128000
    elif "deepseek-r1" in lname:
        max_tokens = 65792
    else:
        max_tokens = 32768
    tags = f"LLM,CHAT,{max_tokens // 1000}K"
    is_tools = "r1" not in lname
    return "chat", tags, max_tokens, is_tools


def _fetch_bailian_models(api_key: str, base_url: str):
    base = (base_url or BAILIAN_DEFAULT_BASE_URL).rstrip("/")
    resp = requests.get(
        f"{base}/models",
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=15,
    )
    resp.raise_for_status()
    body = resp.json()
    return [m["id"] for m in body.get("data", []) if m.get("id")]


def _sync_tongyi_qianwen_models(api_key: str, base_url: str):
    model_names = _fetch_bailian_models(api_key, base_url)
    added, updated, models = 0, 0, []
    for name in model_names:
        model_type, tags, max_tokens, is_tools = _classify_tongyi_model(name)
        row = {
            "fid": "Tongyi-Qianwen",
            "llm_name": name,
            "model_type": model_type,
            "tags": tags,
            "max_tokens": max_tokens,
            "is_tools": is_tools,
            "status": "1",
        }
        n = LLMService.filter_update(
            [LLM.fid == "Tongyi-Qianwen", LLM.llm_name == name],
            {"model_type": model_type, "tags": tags, "max_tokens": max_tokens,
             "is_tools": is_tools, "status": "1"},
        )
        if n:
            updated += 1
        else:
            try:
                LLMService.save(**row)
                added += 1
            except Exception as e:
                logging.warning(f"Tongyi-Qianwen save model {name} failed: {e}")
        models.append({"name": name, "model_type": model_type, "max_tokens": max_tokens})
    return {"added": added, "updated": updated, "total": len(model_names), "models": models}
```

**新增路由：**
```python
@manager.route("/sync_factory_models", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory", "api_key")
async def sync_factory_models():
    req = await get_request_json()
    factory = req["llm_factory"]
    api_key = req["api_key"]
    base_url = req.get("base_url", "")

    if factory not in [f.name for f in get_allowed_llm_factories()]:
        return get_data_error_result(message=f"LLM factory {factory} is not allowed")

    try:
        if factory == "Tongyi-Qianwen":
            result = await asyncio.to_thread(_sync_tongyi_qianwen_models, api_key, base_url)
            return get_json_result(data=result)
        return get_data_error_result(message=f"Sync is not yet supported for {factory}")
    except Exception as e:
        return server_error_response(e)
```

**在 `set_api_key` 保存成功返回前增加自动同步：**
```python
    # ===== 新增：Tongyi-Qianwen 自动同步百炼模型列表 =====
    if factory == "Tongyi-Qianwen":
        try:
            await asyncio.to_thread(
                _sync_tongyi_qianwen_models,
                req["api_key"],
                req.get("base_url", ""),
            )
        except Exception as e:
            logging.warning(f"Tongyi-Qianwen model sync after set_api_key failed: {e}")
    # ================================================

    return get_json_result(data=True)
```

## 4. 回滚方式

本次改动只触及 `api/apps/llm_app.py` 一个文件，回滚步骤：

### 4.1 用 git 回滚（推荐）

```bash
cd /opt/ragflow-0.24.0
git log -- api/apps/llm_app.py    # 找到本次变更 commit
git revert <commit-id>
# 或：直接 checkout 上一个版本
git checkout HEAD~1 -- api/apps/llm_app.py
```

### 4.2 手动回滚

1. 删除 `_classify_tongyi_model` / `_fetch_bailian_models` /
   `_sync_tongyi_qianwen_models` 三个函数定义。
2. 删除路由 `sync_factory_models`。
3. 删除 `set_api_key` 中"自动同步百炼模型列表"那段（注释里有醒目标记）。
4. 移除新加的 `import requests`、`from api.db.db_models import ... LLM`。

### 4.3 数据回滚（可选）

同步过程只会向 `llm` 表（`fid='Tongyi-Qianwen'`）新增/更新模型行，不会删除。
若需要恢复为初始模型列表，可执行：

```sql
DELETE FROM llm WHERE fid = 'Tongyi-Qianwen';
```

之后重启后端（`bash docker/launch_backend_service.sh`），
`init_llm_factory()` 会按 `conf/llm_factories.json` 重新灌入硬编码清单。

## 5. 测试计划

1. **接口联调**
   - 准备百炼 API Key。
   - 直接调用：
     ```bash
     curl -X POST http://<host>:<port>/v1/llm/sync_factory_models \
       -H "Content-Type: application/json" \
       -H "Cookie: session=<已登录态>" \
       -d '{"llm_factory":"Tongyi-Qianwen","api_key":"sk-xxx"}'
     ```
   - 期望：`{"code":0,"data":{"added":N,"updated":M,"total":K,"models":[...]}}`。

2. **自动同步**
   - 在 UI "Model Providers → Tongyi-Qianwen" 中填入 API Key 并保存。
   - 刷新模型列表，应能看到百炼账户下的新模型（如 `qwen3-omni-*` 等以前未在
     硬编码清单里的模型）。

3. **异常路径**
   - 故意传错误 API Key → 应返回 5xx / 错误消息；不影响现有功能。
   - 百炼接口不可达（断网）→ `set_api_key` 仍应成功保存，仅日志告警。

## 6. 影响面评估

- **不破坏**老用户数据：只做 upsert，不删老模型。
- **不修改**前端：`/llm/list` 会自然反映出同步后的新模型。
- **新增**一次外呼百炼的行为，仅在用户主动保存 Tongyi-Qianwen API Key 时触发，
  或通过 `/sync_factory_models` 显式触发；未保存 Key 的用户无任何影响。

## 7. 后续可扩展

- 把 `_sync_tongyi_qianwen_models` 泛化为 `_sync_openai_compatible_models`，
  对 DeepSeek / SiliconFlow / OpenRouter 等 OpenAI 兼容厂商一并支持。
- 增加一个定时任务（cron / apscheduler），每日拉取一次最新模型列表。
- 前端增加"刷新模型列表"按钮，显式调用 `/sync_factory_models`。

## 8. 当前核对结论（2026-04-20）

工作树内 `api/apps/llm_app.py` 已含全部改动（`git status` 显示为 `M`），
`功能变更/model_updata.md` 为未跟踪文件（`??`），均**尚未 commit**。

已逐项核对：

| 核对项 | 位置 | 结论 |
| ------ | ---- | ---- |
| `LLM` 模型字段覆盖 fid / llm_name / model_type / tags / max_tokens / is_tools / status | `api/db/db_models.py:775` | ✔ 所有写入字段均存在 |
| `LLMService.save` / `LLMService.filter_update` | `api/db/services/common_service.py:141,309` | ✔ 继承自 `CommonService` |
| 蓝图 URL 前缀 | `api/apps/__init__.py:267` 由 `llm_app.py` → `page_name=llm`，前缀 `/v1/llm` | ✔ 最终路由为 `POST /v1/llm/sync_factory_models` |
| `api/apps/llm_app.py` 语法 | `python3 -m py_compile` | ✔ 通过 |
| 新增函数 | `_classify_tongyi_model`、`_fetch_bailian_models`、`_sync_tongyi_qianwen_models`、`sync_factory_models` | ✔ 均已就位 |
| `set_api_key` 自动同步钩子 | `api/apps/llm_app.py:234-242` | ✔ 已接入，且用 `try/except` 吞错不阻塞保存 |

## 9. 精确回滚脚本（对应当前未提交状态）

### 9.1 一键丢弃本次未提交改动（最稳）

```bash
cd /opt/ragflow-0.24.0
# 1) 丢弃对 llm_app.py 的修改，回到 first commit 的版本
git checkout -- api/apps/llm_app.py
# 2) 删除本次新增的变更说明文档（非必须，若希望保留文档可跳过）
rm -f "功能变更/model_updata.md"
# 3) 确认回滚结果
git status
```

### 9.2 仅保留文档、仅回滚代码

```bash
cd /opt/ragflow-0.24.0
git checkout -- api/apps/llm_app.py
```

### 9.3 数据库侧回滚（可选）

`_sync_tongyi_qianwen_models` 只会 upsert（新增/更新）`llm` 表中 `fid='Tongyi-Qianwen'`
的行，**不会删除任何已有模型**。如需彻底恢复到 `conf/llm_factories.json` 的硬编码清单：

```sql
DELETE FROM llm WHERE fid = 'Tongyi-Qianwen';
```

然后重启后端，`init_llm_factory()` 会依据 `conf/llm_factories.json` 重新灌入默认清单
（见该 JSON 第 373 行起的 Tongyi-Qianwen 段）。

## 10. 验证/联调命令速查

```bash
# 启动后端前：语法自检
python3 -m py_compile api/apps/llm_app.py

# 进入容器/本机后端运行环境后，调用同步接口
curl -X POST http://127.0.0.1:9380/v1/llm/sync_factory_models \
  -H "Content-Type: application/json" \
  -H "Cookie: session=<登录态>" \
  -d '{"llm_factory":"Tongyi-Qianwen","api_key":"sk-xxx"}'

# 期望返回
# {"code":0,"data":{"added":N,"updated":M,"total":K,"models":[...]}}

# 拉取最新的 Tongyi-Qianwen 模型列表（前端拉的同一接口）
curl http://127.0.0.1:9380/v1/llm/list?model_type=chat \
  -H "Cookie: session=<登录态>"
```
