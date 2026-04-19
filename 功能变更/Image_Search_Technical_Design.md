# RAGFlow 以图搜图功能 - 技术设计文档

> 版本: v1.0 | 日期: 2026-04-01 | 基于 RAGFlow v0.24.0

---

## 目录

- [一、需求概述](#一需求概述)
- [二、现有架构分析](#二现有架构分析)
- [三、技术方案设计](#三技术方案设计)
- [四、详细实现方案](#四详细实现方案)
- [五、数据库与索引变更](#五数据库与索引变更)
- [六、API 接口设计](#六api-接口设计)
- [七、前端交互设计](#七前端交互设计)
- [八、模型选型](#八模型选型)
- [九、实施计划](#九实施计划)
- [十、风险与对策](#十风险与对策)

---

## 一、需求概述

### 1.1 功能目标

在 RAGFlow 的搜索功能中新增"以图搜图"能力，用户可以上传一张图片作为查询条件，系统返回知识库中与之视觉相似的图片及其关联的文本块。

### 1.2 使用场景

| 场景 | 描述 |
|------|------|
| 图片检索 | 上传图片，找到知识库中视觉相似的图片 |
| 图文混合检索 | 同时输入图片和文本描述，提高检索精度 |
| 文档定位 | 通过图片找到其来源文档和页面位置 |

### 1.3 搜索模式定义

| 模式 | 输入 | 匹配目标 | 场景 |
|------|------|---------|------|
| `image_only` | 图片 | 图像向量 (`img_vec`) | 纯视觉相似搜索 |
| `image_text` | 图片 + 文本 | 加权融合向量 | 带描述的精确搜索 |
| `text`（现有） | 文本 | 文本向量 (`q_vec`) | 现有功能不变 |

---

## 二、现有架构分析

### 2.1 当前检索流水线

```
文本查询
  ↓
Dealer.search()                          ← rag/nlp/search.py:74
  ├─ qryr.question(text) → MatchTextExpr    (BM25 全文匹配)
  ├─ get_vector(text, emb_mdl) → MatchDenseExpr  (向量匹配)
  │     └─ emb_mdl.encode_queries(text)
  │     └─ 字段: q_{dim}_vec (如 q_1024_vec)
  ├─ FusionExpr("weighted_sum", weights="0.05,0.95")
  └─ docStoreConn.search(match_expressions)  ← common/doc_store/
       └─ Elasticsearch / Infinity / OceanBase
```

### 2.2 当前向量存储

**写入路径** (`rag/svr/task_executor.py:570`):
```python
async def embedding(docs, mdl, parser_config=None, callback=None):
    # 1. 提取文本
    cnts = [d["content_with_weight"] for d in docs]
    # 2. 编码为向量
    vts, c = await mdl.encode(cnts[i:i+BATCH_SIZE])
    # 3. 加权融合（标题权重 0.1 + 内容权重 0.9）
    vects = title_w * tts + (1 - title_w) * cnts
    # 4. 存储到动态字段
    d[f"q_{len(v)}_vec"] = v  # 如 q_1024_vec
```

**读取路径** (`rag/nlp/search.py:52`):
```python
async def get_vector(txt, emb_mdl, topk=10, similarity=0.1):
    qv, _ = await emb_mdl.encode_queries(txt)
    vector_column_name = f"q_{len(qv)}_vec"
    return MatchDenseExpr(vector_column_name, qv, 'float', 'cosine', topk)
```

### 2.3 当前图片处理方式

当前流程（`rag/app/picture.py`）：
```
图片 → OCR 提取文字 → VLM 生成描述 → 文本分词 → 文本 Embedding → 存储
```

**关键问题**: 图片被转为文本后丢失了视觉信息，无法进行视觉相似度匹配。

### 2.4 已有基础设施（可复用）

| 组件 | 位置 | 复用方式 |
|------|------|---------|
| `img_id` 字段 | docStore 中已有 | 关联图片文件到 MinIO |
| `MatchDenseExpr` | `doc_store_base.py` | 支持任意向量列名 |
| `q_{dim}_vec` 命名 | `mapping.json` 动态模板 | 扩展 `img_{dim}_vec` |
| `FusionExpr` | `search.py` | 支持多向量加权融合 |
| `JinaMultiVecEmbed` | `embedding_model.py:354` | 已支持图片 bytes 编码 |
| MinIO 存储 | `rag/utils/minio_conn.py` | 存储原始图片 |
| `CvModel` 工厂 | `rag/llm/__init__.py` | 图片描述模型注册 |

---

## 三、技术方案设计

### 3.1 整体架构

```
                    ┌──────────────────────────────────────┐
                    │           API Layer                   │
                    │  POST /api/v1/retrieval               │
                    │  (支持 image + question 混合输入)       │
                    └──────────────┬───────────────────────┘
                                   │
                    ┌──────────────┴───────────────────────┐
                    │         Search Engine                  │
                    │         Dealer.search()                │
                    │                                        │
                    │  ┌─────────┐  ┌──────────┐  ┌──────┐ │
                    │  │MatchText│  │MatchDense│  │Fusion│ │
                    │  │ (BM25)  │  │(img_vec) │  │      │ │
                    │  └─────────┘  │(q_vec)   │  └──────┘ │
                    │               └──────────┘            │
                    └──────────────┬───────────────────────┘
                                   │
              ┌────────────────────┼────────────────────┐
              │                    │                     │
    ┌─────────┴──────┐  ┌────────┴────────┐  ┌────────┴────────┐
    │  Text Embedding │  │ Image Embedding  │  │  docStore       │
    │  (现有 encode)   │  │ (新增 encode_img)│  │  ES/Infinity    │
    │  q_{dim}_vec    │  │ img_{dim}_vec    │  │                 │
    └────────────────┘  └─────────────────┘  └─────────────────┘
```

### 3.2 数据流设计

#### 索引阶段（文档入库时）

```
文档解析
  ↓
发现图片 chunk (doc_type_kwd == "image" 或含 img_id)
  ↓
并行处理:
  ├─ [现有] OCR + VLM → 文本 → text_embedding → q_{dim}_vec
  └─ [新增] 图片 bytes → image_embedding → img_{dim}_vec
  ↓
insert_chunks() → docStore
  chunk = {
    "q_1024_vec": [0.1, 0.2, ...],     # 文本向量（现有）
    "img_512_vec": [0.3, 0.4, ...],     # 图片向量（新增）
    "img_id": "minio://bucket/img.jpg", # 图片引用（现有）
    "has_image_int": 1,                 # 是否含图片（新增）
    ...
  }
```

#### 检索阶段（用户查询时）

```
用户上传图片 (+ 可选文本)
  ↓
API 接收 multipart/form-data
  ↓
┌─ 图片输入 ─→ ImageEmbeddingModel.encode(img_bytes)
│               → MatchDenseExpr("img_{dim}_vec", img_vec, cosine)
│
├─ 文本输入 ─→ EmbeddingModel.encode_queries(text)  [现有]
│               → MatchDenseExpr("q_{dim}_vec", text_vec, cosine)
│
└─ 融合 ────→ FusionExpr("weighted_sum", weights="{text_w},{img_w}")
  ↓
docStoreConn.search(match_expressions)
  ↓
返回结果（含图片缩略图 URL）
```

---

## 四、详细实现方案

### 4.1 新增图片 Embedding 模型类型

**文件**: `common/constants.py`

```python
class LLMType(Enum):
    CHAT = "chat"
    EMBEDDING = "embedding"
    RERANK = "rerank"
    IMAGE2TEXT = "image2text"
    SPEECH2TEXT = "speech2text"
    TTS = "tts"
    OCR = "ocr"
    IMAGE_EMBEDDING = "image_embedding"   # ← 新增
```

### 4.2 图片 Embedding 模型基类

**新增文件**: `rag/llm/image_embedding_model.py`

```python
import io
import numpy as np
from abc import ABC, abstractmethod
from PIL import Image


class Base(ABC):
    """图片 Embedding 模型基类"""

    def __init__(self, key, model_name, base_url=""):
        self.key = key
        self.model_name = model_name
        self.base_url = base_url

    @abstractmethod
    def encode(self, images: list[bytes]) -> tuple[np.ndarray, int]:
        """
        将图片编码为向量。

        Args:
            images: 图片二进制数据列表 (JPEG/PNG bytes)

        Returns:
            (vectors: np.ndarray[N, dim], token_count: int)
        """
        raise NotImplementedError

    def encode_queries(self, image: bytes) -> tuple[np.ndarray, int]:
        """编码单张查询图片"""
        vecs, tc = self.encode([image])
        return vecs[0], tc

    @staticmethod
    def preprocess(image_bytes: bytes, max_size: int = 512) -> bytes:
        """预处理图片：缩放到合理尺寸"""
        img = Image.open(io.BytesIO(image_bytes))
        if max(img.size) > max_size:
            img.thumbnail((max_size, max_size), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        return buf.getvalue()
```

### 4.3 CLIP 模型实现

**新增文件**: `rag/llm/image_embedding_model.py`（继续）

```python
import base64
import requests


class OpenCLIPEmbed(Base):
    """基于 OpenCLIP 的图片 Embedding 实现"""

    _FACTORY_NAME = "OpenCLIP"

    def __init__(self, key, model_name, base_url="", **kwargs):
        super().__init__(key, model_name, base_url)
        # 本地模型加载（可选）
        self._model = None
        self._processor = None

    def _ensure_model(self):
        if self._model is None:
            import open_clip
            model, _, preprocess = open_clip.create_model_and_transforms(
                self.model_name, pretrained="openai"
            )
            self._model = model.eval()
            self._processor = preprocess

    def encode(self, images: list[bytes]) -> tuple[np.ndarray, int]:
        import torch
        self._ensure_model()

        processed = []
        for img_bytes in images:
            img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
            processed.append(self._processor(img))

        with torch.no_grad():
            image_input = torch.stack(processed)
            features = self._model.encode_image(image_input)
            features = features / features.norm(dim=-1, keepdim=True)

        return features.cpu().numpy(), len(images)


class JinaImageEmbed(Base):
    """基于 Jina Embeddings v4 的多模态 Embedding（支持文本+图片）"""

    _FACTORY_NAME = "Jina"

    def __init__(self, key, model_name="jina-clip-v2", base_url="", **kwargs):
        super().__init__(key, model_name, base_url or "https://api.jina.ai/v1")

    def encode(self, images: list[bytes]) -> tuple[np.ndarray, int]:
        input_items = []
        for img_bytes in images:
            b64 = base64.b64encode(img_bytes).decode("utf-8")
            input_items.append({"image": b64})

        res = requests.post(
            f"{self.base_url}/embeddings",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model_name, "input": input_items},
        ).json()

        vecs = [np.array(d["embedding"]) for d in res["data"]]
        return np.array(vecs), res.get("usage", {}).get("total_tokens", 0)
```

### 4.4 注册到工厂

**修改文件**: `rag/llm/__init__.py`

```python
# 在 MODULE_MAPPING 中新增
MODULE_MAPPING = {
    ...
    "image_embedding_model": ImageEmbeddingModel,  # ← 新增
}

ImageEmbeddingModel = {}  # 全局注册表，由自动扫描填充
```

### 4.5 修改 Task Executor - 索引阶段生成图片向量

**修改文件**: `rag/svr/task_executor.py`

在现有 `embedding()` 函数之后新增：

```python
async def image_embedding(docs, img_mdl, callback=None):
    """为含有图片的 chunk 生成图片向量"""
    img_chunks = []
    img_bytes_list = []

    for d in docs:
        if not d.get("image"):
            continue
        img_chunks.append(d)
        buf = io.BytesIO()
        d["image"].save(buf, format="JPEG")
        img_bytes_list.append(buf.getvalue())

    if not img_bytes_list:
        return 0, 0

    if callback:
        callback(msg=f"Encoding {len(img_bytes_list)} images...")

    BATCH = 8
    img_vec_size = 0
    for i in range(0, len(img_bytes_list), BATCH):
        batch = img_bytes_list[i:i + BATCH]
        vecs, _ = await thread_pool_exec(img_mdl.encode, batch)
        for j, vec in enumerate(vecs):
            v = vec.tolist()
            img_chunks[i + j][f"img_{len(v)}_vec"] = v
            img_chunks[i + j]["has_image_int"] = 1
            img_vec_size = len(v)

    return len(img_bytes_list), img_vec_size
```

在 `do_handle_task()` 中调用（约第 665 行附近）：

```python
# 现有文本 embedding
tk_count, vector_size = await embedding(chunks, embedding_model, ...)

# 新增图片 embedding（如果租户配置了图片 embedding 模型）
img_embd_id = tenant.get("img_embd_id")  # 需要在 Tenant 模型中新增字段
if img_embd_id:
    img_model = LLMBundle(task["tenant_id"], LLMType.IMAGE_EMBEDDING,
                          llm_name=img_embd_id)
    img_count, img_vec_size = await image_embedding(chunks, img_model, callback)
    if img_count > 0:
        set_progress(task_id, msg=f"Encoded {img_count} image vectors (dim={img_vec_size})")
```

### 4.6 修改搜索引擎 - 支持图片查询

**修改文件**: `rag/nlp/search.py`

在 `Dealer` 类中新增方法：

```python
async def get_image_vector(self, img_bytes, img_emb_mdl, topk=10, similarity=0.1):
    """编码查询图片为向量并生成 MatchDenseExpr"""
    qv, _ = await thread_pool_exec(img_emb_mdl.encode_queries, img_bytes)
    embedding_data = [get_float(v) for v in qv]
    vector_column_name = f"img_{len(embedding_data)}_vec"
    return MatchDenseExpr(
        vector_column_name, embedding_data, 'float', 'cosine',
        topk, {"similarity": similarity}
    )
```

修改 `search()` 方法，支持图片向量：

```python
async def search(self, req, idx_names, kb_ids,
                 emb_mdl=None,
                 img_emb_mdl=None,        # ← 新增
                 highlight=None, rank_feature=None):

    qst = req.get("question", "")
    img_bytes = req.get("image_bytes")     # ← 新增
    search_type = req.get("search_type", "text")  # text | image | hybrid

    # 构建匹配表达式列表
    match_exprs = []

    # 文本匹配（如果有文本输入）
    if qst and search_type in ("text", "hybrid"):
        matchText, _ = self.qryr.question(qst, min_match="60%")
        if matchText:
            match_exprs.append(matchText)
        if emb_mdl:
            matchDense = await self.get_vector(qst, emb_mdl, topk, similarity)
            match_exprs.append(matchDense)

    # 图片匹配（如果有图片输入）
    if img_bytes and img_emb_mdl and search_type in ("image", "hybrid"):
        matchImageDense = await self.get_image_vector(
            img_bytes, img_emb_mdl, topk, similarity
        )
        match_exprs.append(matchImageDense)

    # 融合策略
    if len(match_exprs) > 1:
        if search_type == "hybrid":
            img_w = req.get("image_weight", 0.5)
            text_w = 1.0 - img_w
            weights = ",".join([str(text_w)] * (len(match_exprs) - 1) + [str(img_w)])
        else:
            weights = ",".join(["0.05", "0.95"])
        fusionExpr = FusionExpr("weighted_sum", topk, {"weights": weights})
        match_exprs.append(fusionExpr)

    # 添加过滤条件：仅搜索含图片的 chunk（image_only 模式）
    condition = self._build_condition(req, kb_ids)
    if search_type == "image":
        condition["has_image_int"] = 1

    # 执行搜索
    sres = await self.dataStore.search(
        src, highlightFields, condition, match_exprs,
        orderBy, offset, limit, idx_names, kb_ids,
        agg_fields, rank_feature
    )
    return sres
```

修改 `retrieval()` 方法签名：

```python
async def retrieval(self, question, embd_mdl, tenant_ids, kb_ids,
                    page, page_size, similarity_threshold=0.2,
                    vector_similarity_weight=0.3, top=1024,
                    doc_ids=None, aggs=True, rerank_mdl=None,
                    highlight=False, rank_feature=None,
                    # ← 新增参数
                    image_bytes=None, img_embd_mdl=None,
                    search_type="text", image_weight=0.5):

    req = {
        "question": question,
        "kb_ids": kb_ids,
        "topk": top,
        "similarity": similarity_threshold,
        # 新增
        "image_bytes": image_bytes,
        "search_type": search_type,
        "image_weight": image_weight,
    }

    sres = await self.search(
        req, idx_names, kb_ids,
        emb_mdl=embd_mdl,
        img_emb_mdl=img_embd_mdl,   # ← 新增
        highlight=highlight,
        rank_feature=rank_feature
    )
    ...
```

---

## 五、数据库与索引变更

### 5.1 Elasticsearch 索引映射

**修改文件**: `conf/mapping.json`

在 `dynamic_templates` 中新增图片向量模板：

```json
{
  "img_dense_vector_512": {
    "match": "img_512_vec",
    "mapping": {
      "type": "dense_vector",
      "index": true,
      "similarity": "cosine",
      "dims": 512
    }
  }
},
{
  "img_dense_vector_768": {
    "match": "img_768_vec",
    "mapping": {
      "type": "dense_vector",
      "index": true,
      "similarity": "cosine",
      "dims": 768
    }
  }
},
{
  "img_dense_vector_1024": {
    "match": "img_1024_vec",
    "mapping": {
      "type": "dense_vector",
      "index": true,
      "similarity": "cosine",
      "dims": 1024
    }
  }
}
```

### 5.2 Tenant 模型新增字段

**修改文件**: `api/db/db_models.py`

```python
class Tenant(DataBaseModel):
    ...
    img_embd_id = CharField(max_length=256, null=True, default="",
                            help_text="Image embedding model ID")
```

### 5.3 Chunk 新增字段说明

无需修改数据库模型，因为 chunk 存储在 docStore（ES/Infinity）中，使用动态模板自动映射。新增字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `img_{dim}_vec` | dense_vector | 图片 Embedding 向量 |
| `has_image_int` | integer | 是否含图片（0/1），用于过滤 |

---

## 六、API 接口设计

### 6.1 扩展现有检索接口

**端点**: `POST /api/v1/retrieval`

**请求格式**: `multipart/form-data`（支持图片上传）或 `application/json`（仅文本）

**新增参数**:

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `image` | File | 否 | 查询图片文件 (JPEG/PNG) |
| `image_base64` | string | 否 | 查询图片 Base64 编码 |
| `search_type` | string | 否 | `text`(默认) / `image` / `hybrid` |
| `image_weight` | float | 否 | 图片权重 0~1（hybrid 模式），默认 0.5 |
| `image_embedding_model` | string | 否 | 指定图片 Embedding 模型 |

**请求示例 - 以图搜图**:

```bash
curl -X POST "http://localhost:9380/api/v1/retrieval" \
  -H "Authorization: Bearer <token>" \
  -F "dataset_ids=[\"kb_id_1\"]" \
  -F "search_type=image" \
  -F "image=@query_image.jpg" \
  -F "top_k=10" \
  -F "similarity_threshold=0.3"
```

**请求示例 - 图文混合搜索**:

```bash
curl -X POST "http://localhost:9380/api/v1/retrieval" \
  -H "Authorization: Bearer <token>" \
  -F "dataset_ids=[\"kb_id_1\"]" \
  -F "search_type=hybrid" \
  -F "question=产品架构图" \
  -F "image=@query_image.jpg" \
  -F "image_weight=0.6" \
  -F "top_k=10"
```

**请求示例 - Base64 格式**:

```json
{
  "dataset_ids": ["kb_id_1"],
  "search_type": "image",
  "image_base64": "/9j/4AAQSkZJRg...",
  "top_k": 10,
  "similarity_threshold": 0.3
}
```

### 6.2 响应格式

在现有响应基础上扩展：

```json
{
  "code": 0,
  "data": {
    "total": 5,
    "chunks": [
      {
        "id": "chunk_abc123",
        "content": "图片描述文本...",
        "document_id": "doc_456",
        "dataset_id": "kb_id_1",
        "similarity": 0.92,
        "vector_similarity": 0.95,
        "term_similarity": 0.0,
        "image_id": "minio://ragflow/img_abc.jpg",
        "has_image": true,
        "positions": [[3, 100, 200, 400, 300]],
        "important_keywords": ["架构", "系统"],
        "document_name": "系统设计文档.pdf"
      }
    ],
    "doc_aggs": [
      {"doc_name": "系统设计文档.pdf", "doc_id": "doc_456", "count": 3}
    ]
  }
}
```

### 6.3 SDK 接口实现

**修改文件**: `api/apps/sdk/doc.py`

```python
@manager.route("/retrieval", methods=["POST"])
@token_required
async def retrieval_test(tenant_id):
    # 处理 multipart/form-data（图片上传）
    content_type = request.content_type or ""
    if "multipart" in content_type:
        form = await request.form
        files = await request.files
        req = json.loads(form.get("json", "{}"))
        # 合并 form 字段
        for key in ("dataset_ids", "question", "search_type",
                     "image_weight", "top_k", "similarity_threshold"):
            if key in form:
                req[key] = form[key]
        image_file = files.get("image")
    else:
        req = await get_request_json()
        image_file = None

    # 处理图片输入
    image_bytes = None
    search_type = req.get("search_type", "text")

    if image_file:
        image_bytes = image_file.read()
    elif req.get("image_base64"):
        image_bytes = base64.b64decode(req["image_base64"])

    if search_type in ("image", "hybrid") and not image_bytes:
        return get_data_error_result(
            message="Image is required for image/hybrid search")

    # 获取图片 Embedding 模型
    img_embd_mdl = None
    if image_bytes:
        img_embd_id = req.get("image_embedding_model") or kb.tenant.img_embd_id
        if not img_embd_id:
            return get_data_error_result(
                message="Image embedding model not configured")
        img_embd_mdl = LLMBundle(
            kb.tenant_id, LLMType.IMAGE_EMBEDDING, llm_name=img_embd_id
        )

    # 调用检索
    ranks = await settings.retriever.retrieval(
        question, embd_mdl, tenant_ids, kb_ids,
        page, size, similarity_threshold,
        vector_similarity_weight, top, doc_ids,
        rerank_mdl=rerank_mdl, highlight=highlight,
        rank_feature=rank_feature,
        # 新增参数
        image_bytes=image_bytes,
        img_embd_mdl=img_embd_mdl,
        search_type=search_type,
        image_weight=float(req.get("image_weight", 0.5)),
    )

    # 返回结果（与现有格式兼容）
    ...
```

### 6.4 Python SDK 扩展

**修改文件**: `sdk/python/ragflow_sdk/modules/dataset.py`

```python
class DataSet:
    def retrieval(self, question="", datasets=None, documents=None,
                  offset=0, limit=30, similarity_threshold=0.2,
                  vector_similarity_weight=0.3, top_k=1024,
                  # 新增参数
                  image=None, search_type="text", image_weight=0.5):
        """
        检索知识库。

        Args:
            image: 图片文件路径或 bytes
            search_type: "text" | "image" | "hybrid"
            image_weight: 图片权重 (0~1)
        """
        if isinstance(image, str):
            image = open(image, "rb").read()

        if image:
            # multipart 上传
            files = {"image": ("query.jpg", image, "image/jpeg")}
            data = {"json": json.dumps({...})}
            res = self.post("/retrieval", data=data, files=files)
        else:
            res = self.post("/retrieval", json={...})
        return res
```

---

## 七、前端详细实现方案

### 7.1 现有架构分析

前端搜索基于 **React Query + Zustand + Hooks** 模式：

```
search-home.tsx (搜索首页)
  → hooks.ts: useSendQuestion()
    → use-knowledge-request.ts: useTestRetrieval()
      → knowledge-service.ts: kbService.retrieval_test()
        → POST /api/v1/retrieval
  → search-view.tsx (结果展示)
```

现有搜索仅支持文本 `question` 字段，结果中已有 `image_id` / `img_id` 字段用于展示图片。

### 7.2 TypeScript 接口扩展

**修改文件**: `web/src/interfaces/request/knowledge.ts`

```typescript
// 扩展现有检索请求接口
export interface ITestRetrievalRequestBody {
  question?: string;                    // 文本查询（改为可选）
  similarity_threshold: number;
  vector_similarity_weight: number;
  top_k?: number;
  kb_id?: string[];
  highlight?: boolean;
  // ---- 新增字段 ----
  search_type?: 'text' | 'image' | 'hybrid';  // 搜索模式
  image_base64?: string;                       // 图片 Base64
  image_weight?: number;                       // 图片权重 (0~1)
}
```

**修改文件**: `web/src/interfaces/database/knowledge.ts`

```typescript
// 扩展 chunk 接口
export interface ITestingChunk {
  chunk_id: string;
  content_with_weight: string;
  similarity: number;
  vector_similarity: number;
  term_similarity: number;
  highlight: string;
  image_id: string;          // 已有
  doc_id: string;
  docnm_kwd: string;
  positions: number[][];
  // ---- 新增字段 ----
  has_image?: boolean;       // 是否含图片
  image_similarity?: number; // 图片相似度得分
}
```

### 7.3 API Service 层

**修改文件**: `web/src/services/knowledge-service.ts`

```typescript
// 新增图片检索 API 方法
const methods = {
  // 现有方法...
  retrieval_test: {
    url: retrieval_test,
    method: 'post',
  },
  // ---- 新增 ----
  retrieval_image: {
    url: retrieval_test,  // 复用同一端点，通过 search_type 区分
    method: 'post',
    headers: { 'Content-Type': 'multipart/form-data' },
  },
};
```

新增独立的 multipart 请求方法：

```typescript
// web/src/services/knowledge-service.ts
import axios from 'axios';

export async function retrievalWithImage(params: {
  image: File;
  kb_id: string[];
  search_type: 'image' | 'hybrid';
  question?: string;
  image_weight?: number;
  similarity_threshold?: number;
  top_k?: number;
  page?: number;
  size?: number;
  tenant_id?: string;
}) {
  const formData = new FormData();
  formData.append('image', params.image);

  // 将其他参数作为 JSON 字段附加
  const jsonParams = { ...params };
  delete (jsonParams as any).image;
  formData.append('json', JSON.stringify(jsonParams));

  return axios.post('/api/v1/retrieval', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
}
```

### 7.4 图片搜索 Hook

**修改文件**: `web/src/hooks/use-knowledge-request.ts`

```typescript
import { useMutation } from '@tanstack/react-query';
import { retrievalWithImage } from '@/services/knowledge-service';
import { message } from 'antd';

/**
 * 图片检索 Hook
 */
export const useImageRetrieval = () => {
  const {
    data,
    isPending: loading,
    mutateAsync: searchByImage,
  } = useMutation({
    mutationKey: ['imageRetrieval'],
    gcTime: 0,
    mutationFn: async (params: {
      image: File;
      kbIds: string[];
      question?: string;
      searchType?: 'image' | 'hybrid';
      imageWeight?: number;
      similarityThreshold?: number;
      topK?: number;
      page?: number;
      pageSize?: number;
      tenantId?: string;
    }) => {
      const { data: res } = await retrievalWithImage({
        image: params.image,
        kb_id: params.kbIds,
        search_type: params.searchType ?? 'image',
        question: params.question,
        image_weight: params.imageWeight ?? 0.5,
        similarity_threshold: params.similarityThreshold ?? 0.2,
        top_k: params.topK ?? 1024,
        page: params.page ?? 1,
        size: params.pageSize ?? 10,
        tenant_id: params.tenantId,
      });

      if (res.code === 0) {
        return {
          chunks: res.data.chunks ?? [],
          documents: res.data.doc_aggs ?? [],
          total: res.data.total ?? 0,
        };
      }
      message.error(res.message || 'Image search failed');
      return { chunks: [], documents: [], total: 0 };
    },
  });

  return {
    data: data ?? { chunks: [], documents: [], total: 0 },
    loading,
    searchByImage,
  };
};
```

### 7.5 图片上传工具函数

**新增文件**: `web/src/utils/image-utils.ts`

```typescript
/**
 * 将 File 对象转换为 Base64 字符串
 */
export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result as string;
      // 去掉 data:image/xxx;base64, 前缀
      resolve(result.split(',')[1]);
    };
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

/**
 * 生成图片预览 URL
 */
export function createImagePreview(file: File): string {
  return URL.createObjectURL(file);
}

/**
 * 清理图片预览 URL
 */
export function revokeImagePreview(url: string): void {
  URL.revokeObjectURL(url);
}

/**
 * 验证文件是否为图片
 */
export function isImageFile(file: File): boolean {
  return file.type.startsWith('image/');
}

/**
 * 验证图片大小（默认最大 10MB）
 */
export function validateImageSize(file: File, maxSizeMB = 10): boolean {
  return file.size <= maxSizeMB * 1024 * 1024;
}
```

### 7.6 搜索模式切换组件

**新增文件**: `web/src/pages/next-search/search-mode-tabs.tsx`

```tsx
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { ImageIcon, SearchIcon, Layers2Icon } from 'lucide-react';
import { useTranslation } from 'react-i18next';

export type SearchMode = 'text' | 'image' | 'hybrid';

interface SearchModeTabsProps {
  value: SearchMode;
  onChange: (mode: SearchMode) => void;
}

export function SearchModeTabs({ value, onChange }: SearchModeTabsProps) {
  const { t } = useTranslation();

  return (
    <Tabs value={value} onValueChange={(v) => onChange(v as SearchMode)}>
      <TabsList className="grid w-full grid-cols-3">
        <TabsTrigger value="text" className="gap-1">
          <SearchIcon className="size-4" />
          {t('search.textSearch')}
        </TabsTrigger>
        <TabsTrigger value="image" className="gap-1">
          <ImageIcon className="size-4" />
          {t('search.imageSearch')}
        </TabsTrigger>
        <TabsTrigger value="hybrid" className="gap-1">
          <Layers2Icon className="size-4" />
          {t('search.hybridSearch')}
        </TabsTrigger>
      </TabsList>
    </Tabs>
  );
}
```

### 7.7 图片上传区域组件

**新增文件**: `web/src/pages/next-search/image-upload-zone.tsx`

```tsx
import { useCallback, useState } from 'react';
import { Upload, Button, Image as AntImage } from 'antd';
import { UploadOutlined, DeleteOutlined, PictureOutlined } from '@ant-design/icons';
import { useTranslation } from 'react-i18next';
import { isImageFile, validateImageSize } from '@/utils/image-utils';

interface ImageUploadZoneProps {
  value: File | null;
  onChange: (file: File | null) => void;
  disabled?: boolean;
}

export function ImageUploadZone({ value, onChange, disabled }: ImageUploadZoneProps) {
  const { t } = useTranslation();
  const [previewUrl, setPreviewUrl] = useState<string>('');

  const handleBeforeUpload = useCallback(
    (file: File) => {
      if (!isImageFile(file)) {
        message.error(t('search.onlyImageAllowed'));
        return Upload.LIST_IGNORE;
      }
      if (!validateImageSize(file, 10)) {
        message.error(t('search.imageTooLarge'));
        return Upload.LIST_IGNORE;
      }
      // 生成预览
      const url = URL.createObjectURL(file);
      setPreviewUrl(url);
      onChange(file);
      return false; // 阻止自动上传
    },
    [onChange, t],
  );

  const handleRemove = useCallback(() => {
    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
    }
    setPreviewUrl('');
    onChange(null);
  }, [previewUrl, onChange]);

  return (
    <div className="w-full">
      {!value ? (
        <Upload.Dragger
          accept="image/*"
          showUploadList={false}
          beforeUpload={handleBeforeUpload}
          disabled={disabled}
          className="!border-dashed !border-2 !rounded-lg !p-6"
        >
          <div className="flex flex-col items-center gap-2">
            <PictureOutlined className="text-3xl text-gray-400" />
            <p className="text-sm text-gray-500">
              {t('search.dragImageHere')}
            </p>
            <Button icon={<UploadOutlined />} size="small">
              {t('search.selectImage')}
            </Button>
          </div>
        </Upload.Dragger>
      ) : (
        <div className="relative group rounded-lg border p-2">
          <AntImage
            src={previewUrl}
            alt="query"
            className="max-h-48 object-contain rounded"
            preview={false}
          />
          <Button
            type="text"
            danger
            icon={<DeleteOutlined />}
            onClick={handleRemove}
            className="absolute top-1 right-1 opacity-0 group-hover:opacity-100 transition-opacity"
            size="small"
          />
        </div>
      )}
    </div>
  );
}
```

### 7.8 搜索首页改造

**修改文件**: `web/src/pages/next-search/search-home.tsx`

```tsx
import { useState, useCallback } from 'react';
import { Input, Button, Slider, message } from 'antd';
import { SearchIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { SearchModeTabs, SearchMode } from './search-mode-tabs';
import { ImageUploadZone } from './image-upload-zone';

interface SearchPageProps {
  isSearching: boolean;
  setIsSearching: (v: boolean) => void;
  searchText: string;
  setSearchText: (v: string) => void;
  canSearch?: boolean;
  // ---- 新增 Props ----
  onImageSearch?: (file: File, mode: SearchMode, weight: number) => void;
}

export default function SearchPage({
  searchText,
  setSearchText,
  setIsSearching,
  canSearch,
  onImageSearch,
}: SearchPageProps) {
  const { t } = useTranslation();
  const [searchMode, setSearchMode] = useState<SearchMode>('text');
  const [queryImage, setQueryImage] = useState<File | null>(null);
  const [imageWeight, setImageWeight] = useState<number>(60);

  const handleSearch = useCallback(() => {
    if (canSearch === false) {
      message.warning(t('search.chooseDataset'));
      return;
    }

    if (searchMode === 'text') {
      if (!searchText.trim()) return;
      setIsSearching(true);
    } else if (searchMode === 'image') {
      if (!queryImage) {
        message.warning(t('search.noImageSelected'));
        return;
      }
      onImageSearch?.(queryImage, 'image', imageWeight / 100);
      setIsSearching(true);
    } else if (searchMode === 'hybrid') {
      if (!queryImage && !searchText.trim()) {
        message.warning(t('search.provideTextOrImage'));
        return;
      }
      onImageSearch?.(queryImage!, 'hybrid', imageWeight / 100);
      setIsSearching(true);
    }
  }, [searchMode, searchText, queryImage, imageWeight, canSearch,
      setIsSearching, onImageSearch, t]);

  return (
    <section className="w-full max-w-2xl mx-auto space-y-4">
      {/* 标题 */}
      <h1 className="text-4xl font-bold text-center bg-gradient-to-r
                      from-blue-600 to-purple-600 bg-clip-text text-transparent">
        RAGFlow
      </h1>

      {/* 搜索模式切换 */}
      <SearchModeTabs value={searchMode} onChange={setSearchMode} />

      {/* 文本输入（text 和 hybrid 模式显示） */}
      {searchMode !== 'image' && (
        <Input
          size="large"
          placeholder={t('search.searchGreeting')}
          value={searchText}
          onChange={(e) => setSearchText(e.target.value)}
          onKeyUp={(e) => e.key === 'Enter' && handleSearch()}
          suffix={
            <SearchIcon
              className="size-5 cursor-pointer text-gray-400
                         hover:text-blue-500 transition-colors"
              onClick={handleSearch}
            />
          }
        />
      )}

      {/* 图片上传（image 和 hybrid 模式显示） */}
      {searchMode !== 'text' && (
        <ImageUploadZone value={queryImage} onChange={setQueryImage} />
      )}

      {/* 图片权重滑块（hybrid 模式显示） */}
      {searchMode === 'hybrid' && (
        <div className="flex items-center gap-3">
          <span className="text-sm text-gray-500 whitespace-nowrap">
            {t('search.textWeight')}
          </span>
          <Slider
            className="flex-1"
            min={0}
            max={100}
            value={imageWeight}
            onChange={setImageWeight}
            tooltip={{ formatter: (v) => `${t('search.imageWeight')}: ${v}%` }}
          />
          <span className="text-sm text-gray-500 whitespace-nowrap">
            {t('search.imageWeight')}
          </span>
        </div>
      )}

      {/* 搜索按钮 */}
      <Button type="primary" block size="large" onClick={handleSearch}>
        {t('search.search')}
      </Button>
    </section>
  );
}
```

### 7.9 搜索 Hooks 改造

**修改文件**: `web/src/pages/next-search/hooks.ts`

在 `useSendQuestion` 中新增图片搜索支持：

```typescript
import { useImageRetrieval } from '@/hooks/use-knowledge-request';
import type { SearchMode } from './search-mode-tabs';

export const useSendQuestion = (
  kbIds: string[],
  tenantId?: string,
  searchId: string = '',
) => {
  // 现有 text 搜索逻辑...
  const { send, answer, done } = useSendMessageWithSse(api.ask);
  const { testChunk, data: textResult, loading: textLoading } =
    useTestChunkRetrieval(tenantId);

  // ---- 新增：图片搜索 ----
  const { searchByImage, data: imageResult, loading: imageLoading } =
    useImageRetrieval();

  const [searchMode, setSearchMode] = useState<SearchMode>('text');

  // 文本搜索（现有逻辑不变）
  const sendQuestion = useCallback(
    (question: string, enableAI = true) => {
      setSearchMode('text');
      if (enableAI) {
        setSendingLoading(true);
        send({ kb_ids: kbIds, question, tenantId, search_id: searchId });
      }
      testChunk({
        kb_id: kbIds,
        highlight: true,
        question,
        page: 1,
        size: pagination.pageSize,
      });
    },
    [kbIds, tenantId, searchId],
  );

  // ---- 新增：图片搜索方法 ----
  const sendImageSearch = useCallback(
    async (image: File, mode: SearchMode, imageWeight: number) => {
      setSearchMode(mode);
      setSendingLoading(true);
      try {
        await searchByImage({
          image,
          kbIds,
          question: mode === 'hybrid' ? searchStr : undefined,
          searchType: mode === 'text' ? 'image' : mode,
          imageWeight,
          tenantId,
          page: 1,
          pageSize: pagination.pageSize,
        });
      } finally {
        setSendingLoading(false);
      }
    },
    [kbIds, tenantId, searchStr, pagination.pageSize, searchByImage],
  );

  // 根据模式返回对应结果
  const chunks = searchMode === 'text' ? textResult?.chunks : imageResult?.chunks;
  const total = searchMode === 'text' ? textResult?.total : imageResult?.total;

  return {
    sendQuestion,
    sendImageSearch,      // ← 新增
    searchMode,           // ← 新增
    answer,
    sendingLoading: textLoading || imageLoading,
    chunks,
    total,
    // ... 其他现有返回值
  };
};
```

### 7.10 搜索结果视图改造

**修改文件**: `web/src/pages/next-search/search-view.tsx`

在结果列表中增强图片展示：

```tsx
import { Image as AntImage, Tag, Progress } from 'antd';

interface ImageChunkCardProps {
  chunk: ITestingChunk;
}

function ImageChunkCard({ chunk }: ImageChunkCardProps) {
  const hasImage = chunk.has_image || chunk.image_id || chunk.img_id;
  const imageId = chunk.image_id || chunk.img_id;

  return (
    <div className="flex gap-4 p-4 border rounded-lg hover:shadow-md transition-shadow">
      {/* 图片缩略图 */}
      {hasImage && imageId && (
        <div className="flex-shrink-0 w-32 h-32">
          <AntImage
            src={`/api/v1/document/image/${imageId}`}
            alt="chunk image"
            className="w-full h-full object-cover rounded"
            fallback="/placeholder-image.png"
            preview={{ mask: 'Preview' }}
          />
        </div>
      )}

      {/* 内容区 */}
      <div className="flex-1 min-w-0">
        {/* 文档名 */}
        <div className="text-sm text-gray-500 mb-1">
          {chunk.docnm_kwd}
          {chunk.positions?.[0] && (
            <span className="ml-2">
              - Page {chunk.positions[0][0]}
            </span>
          )}
        </div>

        {/* 文本内容 */}
        <p
          className="text-sm line-clamp-3"
          dangerouslySetInnerHTML={{
            __html: chunk.highlight || chunk.content_with_weight || '',
          }}
        />

        {/* 相似度标签 */}
        <div className="flex gap-2 mt-2">
          <Tag color="blue">
            {t('search.similarity')}: {(chunk.similarity * 100).toFixed(1)}%
          </Tag>
          {chunk.image_similarity != null && (
            <Tag color="green">
              {t('search.imageSimilarity')}:
              {(chunk.image_similarity * 100).toFixed(1)}%
            </Tag>
          )}
          {hasImage && <Tag color="purple">{t('search.containsImage')}</Tag>}
        </div>
      </div>
    </div>
  );
}
```

### 7.11 国际化

**修改文件**: `web/src/locales/zh.ts`

```typescript
search: {
  // 现有 key...
  searchGreeting: '输入问题...',
  // ---- 新增 ----
  textSearch: '文本搜索',
  imageSearch: '以图搜图',
  hybridSearch: '图文混合',
  dragImageHere: '拖拽图片到此处或点击选择',
  selectImage: '选择图片',
  noImageSelected: '请先上传一张图片',
  provideTextOrImage: '请输入文本或上传图片',
  onlyImageAllowed: '仅支持图片文件',
  imageTooLarge: '图片大小不能超过 10MB',
  imageWeight: '图片权重',
  textWeight: '文本权重',
  similarity: '相似度',
  imageSimilarity: '图片相似度',
  containsImage: '含图片',
  search: '搜索',
},
```

**修改文件**: `web/src/locales/en.ts`

```typescript
search: {
  // existing keys...
  textSearch: 'Text Search',
  imageSearch: 'Image Search',
  hybridSearch: 'Hybrid Search',
  dragImageHere: 'Drag image here or click to select',
  selectImage: 'Select Image',
  noImageSelected: 'Please upload an image first',
  provideTextOrImage: 'Please provide text or an image',
  onlyImageAllowed: 'Only image files are supported',
  imageTooLarge: 'Image size cannot exceed 10MB',
  imageWeight: 'Image weight',
  textWeight: 'Text weight',
  similarity: 'Similarity',
  imageSimilarity: 'Image similarity',
  containsImage: 'Has image',
  search: 'Search',
},
```

### 7.12 前端文件变更清单

| 文件 | 操作 | 优先级 | 说明 |
|------|------|--------|------|
| `web/src/interfaces/request/knowledge.ts` | 修改 | P0 | 扩展 `ITestRetrievalRequestBody` |
| `web/src/interfaces/database/knowledge.ts` | 修改 | P0 | 扩展 `ITestingChunk` |
| `web/src/services/knowledge-service.ts` | 修改 | P0 | 新增 `retrievalWithImage()` |
| `web/src/hooks/use-knowledge-request.ts` | 修改 | P0 | 新增 `useImageRetrieval()` Hook |
| `web/src/utils/image-utils.ts` | **新增** | P0 | 图片工具函数 |
| `web/src/pages/next-search/search-mode-tabs.tsx` | **新增** | P1 | 搜索模式切换组件 |
| `web/src/pages/next-search/image-upload-zone.tsx` | **新增** | P1 | 图片上传组件 |
| `web/src/pages/next-search/search-home.tsx` | 修改 | P1 | 集成图片上传和模式切换 |
| `web/src/pages/next-search/hooks.ts` | 修改 | P1 | 新增 `sendImageSearch()` |
| `web/src/pages/next-search/search-view.tsx` | 修改 | P1 | 图片结果卡片展示 |
| `web/src/locales/zh.ts` | 修改 | P2 | 中文国际化 |
| `web/src/locales/en.ts` | 修改 | P2 | 英文国际化 |

### 7.13 交互界面原型

**搜索首页**:

```
┌──────────────────────────────────────────────────┐
│                   RAGFlow                         │
│                                                   │
│  ┌──────────┬──────────┬──────────┐              │
│  │ 文本搜索  │ 以图搜图  │ 图文混合  │  ← 模式切换  │
│  └──────────┴──────────┴──────────┘              │
│                                                   │
│  ┌────────────────────────────────────────┐      │
│  │ 输入搜索文本...                    🔍  │  ← 文本│
│  └────────────────────────────────────────┘      │
│                                                   │
│  ┌────────────────────────────────────────┐      │
│  │                                        │      │
│  │    📷 拖拽图片到此处或点击选择          │  ← 图片│
│  │         [选择图片]                      │      │
│  │                                        │      │
│  └────────────────────────────────────────┘      │
│                                                   │
│  文本权重 ──────────●────── 图片权重   (60%)  ← 权重│
│                                                   │
│  ┌────────────────────────────────────────┐      │
│  │              搜    索                   │      │
│  └────────────────────────────────────────┘      │
└──────────────────────────────────────────────────┘
```

**搜索结果**:

```
┌──────────────────────────────────────────────────┐
│ 搜索结果 (5)                                      │
├──────────────────────────────────────────────────┤
│                                                   │
│  ┌────────┐  系统设计文档.pdf - 第3页             │
│  │        │  系统架构图展示了微服务之间的          │
│  │ 缩略图  │  通信关系，包括API网关、认证...       │
│  │        │  ┌──────────┐ ┌────────────┐          │
│  └────────┘  │相似度: 92%│ │图片相似度:95%│        │
│              └──────────┘ └────────────┘          │
│                                                   │
│  ┌────────┐  技术方案.docx - 第1页               │
│  │        │  数据流转架构图说明了从用户            │
│  │ 缩略图  │  请求到响应的完整链路...              │
│  │        │  ┌──────────┐ ┌──────┐                │
│  └────────┘  │相似度: 87%│ │含图片│                │
│              └──────────┘ └──────┘                │
└──────────────────────────────────────────────────┘
```

---

## 八、模型选型

### 8.1 推荐模型对比

| 模型 | 维度 | 图片+文本 | 部署方式 | 性能 | 推荐场景 |
|------|------|----------|---------|------|---------|
| **CLIP ViT-B/32** | 512 | 是 | 本地 | 快 | MVP 首选，通用场景 |
| **CLIP ViT-L/14** | 768 | 是 | 本地 | 中 | 精度优先 |
| **Jina CLIP v2** | 1024 | 是 | API | 快 | 多语言支持 |
| **SigLIP** | 1024 | 是 | 本地 | 中 | 开源最佳精度 |
| **DINOv2** | 768 | 仅图片 | 本地 | 快 | 纯图片相似度 |

### 8.2 推荐方案

**MVP 阶段**: Jina CLIP v2（API 调用，零部署成本，已有 Jina 集成基础）

**生产阶段**: CLIP ViT-L/14 或 SigLIP（本地部署，无 API 调用费用）

### 8.3 模型配置示例

在 `conf/llm_factories.json` 中新增：

```json
{
  "factory_name": "Jina",
  "models": [
    {
      "model_name": "jina-clip-v2",
      "model_type": "image_embedding",
      "vector_size": 1024
    }
  ]
},
{
  "factory_name": "OpenCLIP",
  "models": [
    {
      "model_name": "ViT-B-32",
      "model_type": "image_embedding",
      "vector_size": 512
    },
    {
      "model_name": "ViT-L-14",
      "model_type": "image_embedding",
      "vector_size": 768
    }
  ]
}
```

---

## 九、实施计划

### 9.1 分阶段实施

#### 第一阶段：基础能力（预计 2-3 周）

| 任务 | 涉及文件 | 工作量 |
|------|---------|--------|
| 新增 `LLMType.IMAGE_EMBEDDING` | `common/constants.py` | 小 |
| 实现图片 Embedding 模型基类和 Jina 实现 | `rag/llm/image_embedding_model.py`（新增） | 中 |
| 注册到 LLM 工厂 | `rag/llm/__init__.py` | 小 |
| ES mapping 新增 `img_*_vec` 模板 | `conf/mapping.json` | 小 |
| Tenant 模型新增 `img_embd_id` | `api/db/db_models.py` | 小 |
| 索引阶段生成图片向量 | `rag/svr/task_executor.py` | 中 |
| 搜索引擎支持图片向量查询 | `rag/nlp/search.py` | 中 |

#### 第二阶段：API 与 SDK（预计 1-2 周）

| 任务 | 涉及文件 | 工作量 |
|------|---------|--------|
| 扩展 `/retrieval` 端点 | `api/apps/sdk/doc.py` | 中 |
| Python SDK 支持 | `sdk/python/ragflow_sdk/` | 小 |
| 系统设置页面添加图片模型配置 | `api/apps/llm_app.py` | 小 |
| Infinity/OceanBase 适配 | `common/doc_store/infinity_conn_base.py` 等 | 中 |

#### 第三阶段：前端与优化（预计 1-2 周）

| 任务 | 涉及文件 | 工作量 |
|------|---------|--------|
| 搜索界面图片上传 | `web/src/pages/next-search/` | 中 |
| 结果展示图片缩略图 | `web/src/components/` | 小 |
| Agent Retrieval 组件支持 | `agent/component/retrieval.py` | 小 |
| 性能测试与优化 | - | 中 |

### 9.2 代码改动量预估

| 类别 | 新增 | 修改 | 合计 |
|------|------|------|------|
| 后端核心 | ~400 行 | ~200 行 | ~600 行 |
| API 层 | ~150 行 | ~100 行 | ~250 行 |
| 前端 | ~300 行 | ~100 行 | ~400 行 |
| 配置/映射 | ~50 行 | ~20 行 | ~70 行 |
| 测试 | ~300 行 | - | ~300 行 |
| **合计** | **~1200 行** | **~420 行** | **~1620 行** |

---

## 十、风险与对策

### 10.1 技术风险

| 风险 | 影响 | 对策 |
|------|------|------|
| 图片向量维度与文本向量不同 | 无法共用向量字段 | 使用独立字段 `img_{dim}_vec`，与 `q_{dim}_vec` 分离 |
| 大量图片导致索引膨胀 | 存储和查询性能下降 | 仅对含图片的 chunk 生成图片向量；支持配置开关 |
| CLIP 模型本地部署资源消耗 | GPU 内存占用 | MVP 用 API（Jina），生产环境评估后再本地化 |
| 现有知识库无图片向量 | 旧数据不支持以图搜图 | 提供批量重建向量的工具脚本 |
| Infinity/OceanBase 兼容性 | 不同引擎向量支持差异 | 复用现有 `DocStoreConnection` 抽象，逐引擎适配 |

### 10.2 兼容性保证

| 项目 | 保证 |
|------|------|
| 现有文本搜索 | 不受影响，`search_type` 默认为 `text` |
| 现有 API 格式 | 完全向后兼容，新参数均为可选 |
| 未配置图片模型的租户 | 正常使用文本搜索，图片搜索返回配置提示 |
| 不含图片的知识库 | 图片搜索返回空结果 |

### 10.3 性能预期

| 指标 | 预期值 |
|------|--------|
| 图片编码延迟（API） | 200-500ms / 张 |
| 图片编码延迟（本地 CLIP） | 50-100ms / 张 |
| 图片向量额外存储 | ~4KB / chunk（1024 维 float32） |
| 搜索延迟增加 | < 50ms（额外一次向量匹配） |

---

## 附录

### A. 涉及文件清单

| 文件 | 操作 | 说明 |
|------|------|------|
| `common/constants.py` | 修改 | 新增 `LLMType.IMAGE_EMBEDDING` |
| `rag/llm/image_embedding_model.py` | **新增** | 图片 Embedding 模型基类和实现 |
| `rag/llm/__init__.py` | 修改 | 注册 `ImageEmbeddingModel` 工厂 |
| `rag/svr/task_executor.py` | 修改 | 新增 `image_embedding()` 函数 |
| `rag/nlp/search.py` | 修改 | `Dealer` 支持图片向量查询 |
| `api/apps/sdk/doc.py` | 修改 | 检索端点支持图片输入 |
| `api/db/db_models.py` | 修改 | `Tenant` 新增 `img_embd_id` |
| `conf/mapping.json` | 修改 | 新增 `img_*_vec` 动态模板 |
| `conf/llm_factories.json` | 修改 | 新增图片 Embedding 模型配置 |
| `sdk/python/ragflow_sdk/` | 修改 | SDK 支持图片检索 |
| `web/src/pages/next-search/` | 修改 | 前端图片上传和搜索模式 |

### B. 数据迁移

对于已有知识库，提供离线脚本重建图片向量：

```bash
python tools/rebuild_image_vectors.py \
  --kb-id <knowledge_base_id> \
  --img-model "jina-clip-v2" \
  --batch-size 16
```

---

*文档版本: v1.0 | 基于 RAGFlow v0.24.0*
