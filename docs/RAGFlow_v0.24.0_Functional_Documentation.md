# RAGFlow v0.24.0 功能文档

> 基于深度文档理解的开源 RAG（检索增强生成）引擎

---

## 目录

- [一、项目概述](#一项目概述)
- [二、系统架构](#二系统架构)
- [三、后端 API 模块](#三后端-api-模块)
- [四、数据模型](#四数据模型)
- [五、RAG 核心处理引擎](#五rag-核心处理引擎)
- [六、文档解析与视觉处理](#六文档解析与视觉处理)
- [七、LLM 模型集成](#七llm-模型集成)
- [八、Agent 工作流系统](#八agent-工作流系统)
- [九、前端架构](#九前端架构)
- [十、Python SDK](#十python-sdk)
- [十一、MCP 服务](#十一mcp-服务)
- [十二、部署与基础设施](#十二部署与基础设施)
- [十三、测试框架](#十三测试框架)
- [十四、安全机制](#十四安全机制)

---

## 一、项目概述

### 1.1 定位

RAGFlow 是由 InfiniFlow 团队开发的企业级 RAG 引擎，核心特点是**深度文档理解**。与简单的文本切割不同，RAGFlow 通过布局识别、OCR、表格结构识别等视觉技术，对文档进行语义级别的解析和分块，显著提升 RAG 检索质量。

### 1.2 核心能力

| 能力 | 说明 |
|------|------|
| 深度文档解析 | 基于视觉模型的 PDF/Word/Excel/PPT 布局识别和结构化提取 |
| 多模态 RAG | 支持文本、图像、表格、音频、视频等多种内容类型 |
| 知识图谱 | GraphRAG / RAPTOR / MindMap 高级知识组织 |
| Agent 工作流 | 可视化拖拽编排，支持 40+ 组件，LLM 工具调用 |
| 多模型支持 | 集成 40+ LLM 提供商，支持聊天、嵌入、重排序、OCR、TTS 等 |
| 企业级部署 | Docker Compose / Kubernetes，多数据库支持，分布式任务处理 |

### 1.3 技术栈

```
后端:   Python 3.12 / Quart (异步 Flask) / Peewee ORM
前端:   React 18 / TypeScript / UmiJS / Ant Design / Zustand / XYFlow
存储:   MySQL / Elasticsearch|Infinity|OceanBase / Redis / MinIO
AI:     ONNX Runtime / PaddleOCR / XGBoost / 40+ LLM 提供商
部署:   Docker Compose / Kubernetes (Helm) / Nginx
```

---

## 二、系统架构

### 2.1 整体架构图

```
                          ┌─────────────────────────────┐
                          │     Frontend (React/TS)      │
                          │   UmiJS + Ant Design + XYFlow│
                          └──────────────┬──────────────┘
                                         │ HTTP/SSE
                          ┌──────────────┴──────────────┐
                          │        Nginx (反向代理)       │
                          └──────────────┬──────────────┘
                                         │
              ┌──────────────────────────┼──────────────────────────┐
              │                          │                          │
    ┌─────────┴─────────┐    ┌──────────┴──────────┐    ┌─────────┴─────────┐
    │   RAGFlow API     │    │   Task Executor     │    │   Admin Server    │
    │  (Quart 9380)     │    │  (后台任务处理)       │    │  (管理 9381)       │
    └─────────┬─────────┘    └──────────┬──────────┘    └───────────────────┘
              │                          │
    ┌─────────┴──────────────────────────┴─────────────────┐
    │                    Service Layer                      │
    │  KnowledgebaseService / DocumentService / DialogService│
    │  TaskService / FileService / UserService / LLMBundle  │
    └─────────┬──────────────────────────┬─────────────────┘
              │                          │
    ┌─────────┴─────────┐    ┌──────────┴──────────┐
    │   Data Layer      │    │   RAG Engine         │
    │  MySQL (Peewee)   │    │  Parser → Splitter   │
    │  Redis (Cache)    │    │  → Tokenizer → Store │
    │  MinIO (Files)    │    │  GraphRAG / RAPTOR   │
    └───────────────────┘    └──────────┬──────────┘
                                        │
                             ┌──────────┴──────────┐
                             │   Doc Store          │
                             │  Elasticsearch       │
                             │  / Infinity          │
                             │  / OceanBase         │
                             └─────────────────────┘
```

### 2.2 服务组件

| 进程 | 端口 | 功能 | 可选 |
|------|------|------|------|
| RAGFlow API | 9380 | Web API 服务，处理所有 HTTP 请求 | 否 |
| Task Executor | - | 后台异步任务（文档解析、向量化等） | 可禁用 |
| Data Sync | - | 外部数据源同步 | 可禁用 |
| Admin Server | 9381 | 管理后台 | 可启用 |
| MCP Server | - | Model Context Protocol 服务 | 可启用 |
| Nginx | 80/443 | 反向代理和静态文件服务 | 否 |

### 2.3 数据存储

| 存储 | 用途 | 存储内容 |
|------|------|----------|
| MySQL | 关系型元数据 | 用户、知识库、文档、对话、任务等 |
| Elasticsearch/Infinity/OceanBase | 文档向量存储 | 分块内容、向量嵌入、全文索引 |
| Redis | 缓存与消息队列 | 会话缓存、分布式锁、任务队列 |
| MinIO | 对象存储 | 原始文件、文档附件 |

---

## 三、后端 API 模块

### 3.1 入口与初始化

**主入口**: `api/ragflow_server.py`

启动流程：
1. 解析命令行参数（`--version`、`--debug`、`--init-superuser`）
2. 初始化数据库表和初始数据
3. 加载全局插件管理器
4. 启动后台进度更新线程（使用 Redis 分布式锁确保集群唯一）
5. 启动 Quart HTTP 服务器

**路由注册**: `api/apps/__init__.py`

采用动态路由注册机制，扫描 `api/apps/` 下所有 `*_app.py` 文件，自动创建 Blueprint 并注册到应用。

URL 前缀规则：
- 客户端: `/api/v1/<module_name>`
- SDK: `/v1/<module_name>`

### 3.2 认证系统

支持两种认证方式：

| 方式 | 格式 | 适用场景 |
|------|------|----------|
| JWT Token | `Authorization: <token>` | Web 前端登录 |
| API Token | `Authorization: Bearer <api_token>` | 第三方 API 集成 |

核心装饰器：
- `@login_required` - 强制认证
- `@validate_request(*args)` - 参数验证
- `@not_allowed_parameters(*params)` - 禁止修改敏感字段

### 3.3 API 端点一览

#### 3.3.1 用户管理 (`user_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/login` | POST | 用户登录（Email + 密码） |
| `/logout` | POST | 用户登出 |
| `/signup` | POST | 用户注册 |
| `/profile` | GET/POST | 获取/更新用户资料 |
| `/password` | POST | 修改密码 |

支持 OTP 一次性密码验证和第三方 OAuth 认证。

#### 3.3.2 知识库管理 (`kb_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/create` | POST | 创建知识库 |
| `/update` | POST | 更新知识库配置 |
| `/detail` | GET | 获取知识库详情 |
| `/list` | POST | 列出知识库 |
| `/rm` | POST | 删除知识库（级联删除所有文档和分块） |
| `/<kb_id>/tags` | GET | 获取知识库标签 |
| `/<kb_id>/knowledge_graph` | GET/DELETE | 知识图谱查看/删除 |
| `/run_graphrag` | POST | 运行 GraphRAG 构建 |
| `/run_raptor` | POST | 运行 RAPTOR 分层摘要 |
| `/run_mindmap` | POST | 运行 MindMap 构建 |
| `/check_embedding` | POST | 验证嵌入模型一致性 |

**删除流程**: 获取关联文档 → 逐一删除文档及分块 → 删除文件映射 → 删除 docStore 索引 → 删除数据库记录

#### 3.3.3 文档管理 (`document_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/upload` | POST | 上传文档到知识库 |
| `/web_crawl` | POST | 爬取网页并转为 PDF |
| `/create` | POST | 创建空白文档 |
| `/list` | GET | 列出知识库文档 |
| `/rm` | POST | 删除文档 |
| `/rename` | POST | 重命名文档 |
| `/change_parser` | POST | 更换解析器 |
| `/run` | POST | 触发文档解析 |
| `/cancel` | POST | 取消解析任务 |

**文档上传流程**:
```
文件上传 → 类型验证 → 存储到 MinIO → 创建 Document 记录
→ 创建 File2Document 映射 → 创建解析任务 → 入队 Redis
```

#### 3.3.4 分块管理 (`chunk_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/list` | POST | 列出文档分块（支持搜索和高亮） |
| `/get` | GET | 获取分块详情 |
| `/set` | POST | 更新分块内容（自动重新分词和向量化） |
| `/change_status` | POST | 启用/禁用分块 |
| `/cancel_chunking` | POST | 取消分块处理 |
| `/delete` | DELETE | 删除分块 |

#### 3.3.5 对话管理 (`dialog_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/set` | POST | 创建/更新对话配置 |
| `/get` | GET | 获取对话详情 |
| `/list` | GET | 列出对话 |
| `/rm` | POST | 删除对话 |

对话配置关键字段：
- `kb_ids` - 关联的知识库列表
- `llm_id` - 使用的 LLM 模型
- `prompt_config` - 提示词配置（系统提示、参数模板）
- `top_n` / `similarity_threshold` - 检索参数
- `rerank_id` - 重排序模型

#### 3.3.6 对话历史 (`conversation_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/set` | POST | 创建/更新对话历史 |
| `/get` | GET | 获取对话历史 |
| `/rm` | POST | 删除对话历史 |

支持 SSE（Server-Sent Events）流式返回对话内容。

#### 3.3.7 Canvas/Agent (`canvas_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/templates` | GET | 获取 Canvas 模板列表 |
| `/set` | POST | 创建/更新 Canvas |
| `/get/<canvas_id>` | GET | 获取 Canvas 详情 |
| `/rm` | POST | 删除 Canvas |
| `/completion` | POST | 执行 Canvas 工作流 |

两种 Canvas 类型：
- **Agent Canvas** - 基于 LLM 的对话式工作流，SSE 流式返回
- **DataFlow Canvas** - 数据处理管道，异步任务执行

#### 3.3.8 文件管理 (`file_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/upload` | POST | 上传文件 |
| `/create` | POST | 创建文件夹 |
| `/rm` | POST | 删除文件/文件夹 |
| `/move` | POST | 移动文件 |
| `/list` | GET | 列出文件夹内容 |
| `/rename` | POST | 重命名文件 |

支持层次化文件系统，与知识库文件系统独立。

#### 3.3.9 搜索管理 (`search_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/create` | POST | 创建搜索配置 |
| `/update` | POST | 更新搜索配置 |
| `/get` | GET | 获取搜索详情 |
| `/list` | GET | 列出搜索配置 |
| `/rm` | POST | 删除搜索 |

#### 3.3.10 API Token (`api_app.py`)

| 端点 | 方法 | 功能 |
|------|------|------|
| `/new_token` | POST | 创建 API Token |
| `/token_list` | GET | 列出 Token |
| `/rm` | POST | 删除 Token |
| `/stats` | GET | 获取统计信息 |

### 3.4 核心工作流

#### 问答检索流程

```
用户提交问题
    ↓
获取对话配置 (Dialog)
    ↓
检索相关分块
  ├─ 查询所有关联知识库 (kb_ids)
  ├─ 全文搜索 + 向量搜索 (混合检索)
  ├─ 可选: 重排序 (Rerank)
  └─ 返回 Top-N 分块
    ↓
构建 LLM 提示
  ├─ 系统提示 + 检索分块
  ├─ 对话历史
  └─ 用户问题
    ↓
调用 LLM 生成答案 (SSE 流式)
    ↓
保存到对话历史 + 返回答案和参考
```

---

## 四、数据模型

### 4.1 核心模型关系

```
User ──1:N── Tenant ──1:N── Knowledgebase ──1:N── Document ──1:N── Chunk (docStore)
  │                  │                                  │
  │                  ├──1:N── Dialog ──1:N── Conversation
  │                  │
  │                  ├──1:N── UserCanvas
  │                  │
  │                  └──1:N── APIToken
  │
  └──1:N── File ──N:N── Document (via File2Document)
```

### 4.2 主要模型字段

#### User（用户）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| email | String | 登录邮箱 |
| password | String | 加密密码 |
| access_token | String | JWT Token |
| nickname | String | 昵称 |
| avatar | String | 头像 |
| status | Enum | 账户状态 |

#### Tenant（租户）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| name | String | 租户名称 |
| llm_id | String | 默认 LLM |
| embd_id | String | 默认嵌入模型 |
| img2txt_id | String | 图像识别模型 |
| asr_id | String | 语音识别模型 |

#### Knowledgebase（知识库）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| name | String | 名称（不超过 255 字节） |
| tenant_id | FK | 所属租户 |
| parser_id | String | 默认解析器类型 |
| embd_id | String | 嵌入模型 |
| language | String | 语言 |
| doc_num | Integer | 文档数量 |
| token_num | Integer | Token 总数 |
| chunk_num | Integer | 分块总数 |
| permission | Enum | 权限（公开/私有） |
| parser_config | JSON | 解析配置 |
| pagerank | Float | PageRank 权重 |

#### Document（文档）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| kb_id | FK | 所属知识库 |
| name | String | 文档名称 |
| type | Enum | 文件类型（pdf/docx/image/audio/video/text） |
| location | String | MinIO 存储路径 |
| size | Integer | 文件大小 |
| parser_id | String | 解析器 |
| parser_config | JSON | 解析配置 |
| chunk_num | Integer | 分块数 |
| token_num | Integer | Token 数 |
| run | Integer | 运行状态（0=未开始, 1=运行中, 2=完成, -1=失败） |
| progress | Float | 解析进度（0-100%） |

#### Chunk（分块，存储在 docStore）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | String | 分块 ID |
| doc_id | String | 文档 ID |
| kb_id | String | 知识库 ID |
| content_with_weight | Text | 分块内容 |
| content_ltks | Text | 长分词 |
| content_sm_ltks | Text | 短分词 |
| important_kwd | List | 重要关键词 |
| question_kwd | List | 问题关键词 |
| page_num_int | Integer | 页码 |
| position_int | List | 位置坐标 |
| available_int | Integer | 可用状态 |
| [vector] | FloatArray | 向量嵌入 |

#### Dialog（对话配置）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| tenant_id | FK | 所属租户 |
| name | String | 名称 |
| kb_ids | List | 关联知识库列表 |
| llm_id | String | LLM 模型 |
| prompt_config | JSON | 提示配置 |
| similarity_threshold | Float | 相似度阈值 |
| top_n | Integer | 检索块数 |
| rerank_id | String | 重排序模型 |

#### UserCanvas（Canvas 工作流）
| 字段 | 类型 | 说明 |
|------|------|------|
| id | UUID | 主键 |
| user_id | FK | 所有者 |
| title | String | 标题 |
| dsl | JSON | DSL 定义 |
| canvas_category | Enum | 类型（Agent / DataFlow） |

---

## 五、RAG 核心处理引擎

### 5.1 处理管道架构

```
文档输入
    ↓
Parser (解析) ──── 支持 PDF/Excel/Word/PPT/图像/音频/视频
    ↓
Splitter (分割) ── 按分隔符和 Token 大小分割，支持重叠
    ↓
Tokenizer (分词) ─ 全文索引令牌 + 向量嵌入（双路径）
    ↓
Extractor (提取) ─ LLM 提取元数据、目录、关键词
    ↓
HierarchicalMerger (合并) ─ 按正则表达式模式分层组织
    ↓
存储到 docStore (Elasticsearch / Infinity)
```

### 5.2 Parser（文档解析器）

支持的解析策略：

| 文档类型 | 解析器 | 输出格式 |
|---------|--------|---------|
| PDF | deepdoc (RAGFlowPdfParser) / plain_text / vlm / tcadp | JSON / Markdown |
| Excel/CSV | RAGFlowExcelParser | JSON / Markdown / HTML |
| Word | DOCX 解析器 | JSON / Markdown |
| PowerPoint | PPT 解析器 | JSON / Markdown |
| 图像 | 视觉模型 + OCR | JSON |
| 音频/视频 | ASR 转文本 | JSON |
| Email | 邮件解析器 | Text / JSON |
| Markdown/Text | 纯文本处理 | Text |

### 5.3 Splitter（分块器）

配置参数：

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `chunk_token_size` | 块的 Token 大小限制 | 512 |
| `delimiters` | 主分隔符列表 | `["\n", "。", ".", "!", "?"]` |
| `overlapped_percent` | 块间重叠百分比 | 0 |
| `children_delimiters` | 次级分隔符（分层分割） | 可选 |
| `table_context_size` | 表格上下文大小 | - |
| `image_context_size` | 图像上下文大小 | - |

处理流程：主分隔符分割 → naive_merge 合并 → 可选次级分割 → 附加媒体上下文

### 5.4 Tokenizer（分词器）

**双路径处理**：

1. **全文索引路径** - 生成搜索用令牌：
   - `title_tks` / `title_sm_tks` - 标题分词
   - `content_ltks` / `content_sm_ltks` - 内容分词
   - `important_tks` / `important_kwd` - 关键词分词
   - `question_tks` / `question_kwd` - 问题分词

2. **向量嵌入路径** - 生成语义向量：
   - 批处理编码（EMBEDDING_BATCH_SIZE）
   - 文件名向量加权：`vec = title_w * title_vec + (1-title_w) * content_vec`
   - Token 计数追踪

### 5.5 高级知识组织

#### GraphRAG（知识图谱）
- 使用 LLM 提取实体和关系
- 多轮抽取迭代（Gleanings）确保完整性
- 基于 NetworkX 构建图形
- Leiden 算法进行社区检测

#### RAPTOR（分层摘要）
- 递归抽象处理和转换
- 构建多层摘要树
- 支持不同粒度的检索

#### MindMap（思维导图）
- 文档结构化为思维导图
- 辅助导航和检索

### 5.6 Pipeline（管道执行）

- 继承 Graph 类，支持组件化执行
- 回调系统：进度报告到 Redis
- 异步执行：顺序组件调用
- 任务取消支持（通过 TaskService 集成）
- 进度计算：基于组件完成百分比

---

## 六、文档解析与视觉处理

### 6.1 PDF 深度解析 (`deepdoc/parser/pdf_parser.py`)

**RAGFlowPdfParser** 核心能力：

1. **布局识别** - 基于 ONNX 的深度学习模型，检测 11 种布局类型：
   - Text（文本）、Title（标题）
   - Figure（图形）、Figure caption（图标题）
   - Table（表格）、Table caption（表标题）
   - Header（页头）、Footer（页脚）
   - Reference（参考文献）、Equation（公式）

2. **表格结构识别** - TableStructureRecognizer
   - 单元格位置检测
   - 行列合并检测
   - 表格头识别

3. **OCR** - 基于 PaddleOCR
   - 文本检测 + 文本识别
   - 支持 GPU 加速
   - 可配置置信度阈值

4. **XGBoost 模型** - 判断文本应垂直/水平连接

5. **坐标提取** - 保留位置信息用于前端展示

### 6.2 Excel 解析 (`deepdoc/parser/excel_parser.py`)

- 支持 .xlsx、.xls、.csv 格式
- 多引擎：openpyxl（默认）、pandas、calamine
- 文件类型魔术字节检测
- 输出 JSON / Markdown / HTML 三种格式
- 自动数据清理（移除非法 XML 字符）

### 6.3 视觉处理 (`deepdoc/vision/`)

| 模块 | 功能 | 技术 |
|------|------|------|
| OCR | 文本检测与识别 | ONNX + PaddleOCR |
| LayoutRecognizer | 页面布局分析 | ONNX + NMS 后处理 |
| TableStructureRecognizer | 表格结构识别 | 深度学习模型 |

支持 CPU/GPU/Ascend 多种加速方式。

---

## 七、LLM 模型集成

### 7.1 工厂模式架构

RAGFlow 采用工厂模式管理 LLM 集成，支持 7 个模型类别：

| 类别 | 说明 | 提供商数量 |
|------|------|-----------|
| ChatModel | 聊天对话 | 40+ |
| EmbeddingModel | 文本向量化 | 30+ |
| RerankModel | 重排序 | 10+ |
| CvModel | 计算机视觉 | 多个 |
| Seq2txtModel | 序列转文本 | 多个 |
| TTSModel | 文本转语音 | 多个 |
| OcrModel | 光学字符识别 | 多个 |

### 7.2 支持的 LLM 提供商

**聊天模型（部分列表）**：

| 分类 | 提供商 |
|------|--------|
| OpenAI 系列 | OpenAI、Azure OpenAI、LocalAI、LM-Studio、VLLM |
| 本地部署 | Xinference、HuggingFace、ModelScope、Ollama |
| 国内云服务 | 通义千问、智谱 AI、百川、火山引擎、MiniMax、月之暗面 |
| 国际云服务 | Google Gemini/Vertex AI、Anthropic Claude、Cohere |
| 推理服务 | Groq、DeepInfra、Together AI、NVIDIA、OpenRouter |
| 专业推理 | QWQ、Qwen3（含推理计数器）、DeepSeek |

**LiteLLM 集成**：通过 LiteLLM 统一接口支持 34+ 额外提供商。

### 7.3 模型能力

**ChatModel 基类功能**：
- 错误分类和自动重试（指数退避）
- 流式响应和缓冲处理
- 工具/函数调用支持
- 异步/同步双模式
- 可配置生成参数（temperature、top_p、max_tokens 等）

**EmbeddingModel 基类功能**：
- 批处理编码
- 最大 Token 限制（因模型而异：500-30000）
- 查询/文档分别编码

**LLMBundle 封装**：
```python
# 向量化
vectors, token_counts = bundle.encode(texts, batch_size=16)

# 流式聊天
async for kind, value, state in bundle.async_chat_streamly_delta(
    system_prompt, messages, llm_setting
):
    ...

# 重排序
scores = bundle.rerank(query, passages)
```

---

## 八、Agent 工作流系统

### 8.1 架构概述

Agent 系统基于可视化 DAG（有向无环图）工作流引擎，支持拖拽编排复杂的 AI 工作流。

**DSL 结构**：
```json
{
  "components": {
    "component_id": {
      "obj": {"component_name": "ComponentType", "params": {}},
      "downstream": ["next_ids"],
      "upstream": ["prev_ids"]
    }
  },
  "path": ["executed_component_ids"],
  "globals": {
    "sys.query": "",
    "sys.user_id": "tenant_id",
    "sys.conversation_turns": 0,
    "sys.files": [],
    "sys.history": []
  }
}
```

### 8.2 核心组件（40+）

#### 流程控制组件

| 组件 | 功能 | 关键参数 |
|------|------|---------|
| **Begin** | 工作流入口 | mode（conversational/task/Webhook）、prologue |
| **Categorize** | 意图分类 | category_description、message_history_window_size |
| **Switch** | 条件分支 | conditions[]、operators |
| **Loop/LoopItem** | 循环控制 | loop_variables、termination_condition、max_count |
| **Iteration/IterationItem** | 迭代处理 | 列表遍历 |
| **VariableAssigner** | 变量赋值 | 动态变量设置 |
| **VariableAggregator** | 变量聚合 | 多变量组合 |

#### AI 组件

| 组件 | 功能 | 关键参数 |
|------|------|---------|
| **LLM** | 大模型调用 | llm_id、sys_prompt、temperature、max_tokens、cite |
| **Agent** | 智能代理 | tools[]、mcp[]、max_rounds=5 |
| **Retrieval** | 知识库检索 | kb_ids、similarity_threshold、top_n、rerank_id |
| **Message** | 消息输出 | content[]、stream、output_format、auto_play |

#### 数据处理组件

| 组件 | 功能 |
|------|------|
| **DataOperations** | 数据查询/过滤/合并 |
| **StringTransform** | 字符串拆分/合并 |
| **ExcelProcessor** | Excel 文件处理 |
| **DocsGenerator** | 文档生成 |
| **Invoke** | HTTP API 调用 |

#### 文档处理组件

| 组件 | 功能 |
|------|------|
| **Parser** | 文档解析 |
| **Splitter** | 文本分块 |
| **Extractor** | 信息提取 |
| **Tokenizer** | 分词和向量化 |
| **HierarchicalMerger** | 分层合并 |

### 8.3 工具集成（24 个内置工具）

| 分类 | 工具 |
|------|------|
| 搜索 | DuckDuckGo、Google、Google Scholar、arXiv、SearXNG、Tavily |
| 爬虫 | Crawler |
| 财经 | AKShare、Tushare、Yahoo Finance、金十、问财 |
| 科学 | PubMed（医学文献）、和风天气 |
| 代码 | code_exec（Python/Node.js 沙箱） |
| 知识 | Retrieval（RAG 检索） |
| 通信 | Email |
| 数据库 | SQL 执行 |
| 翻译 | DeepL |
| 开发 | GitHub API |

### 8.4 变量系统

```
{component_id@variable_name}    → 组件输出变量
sys.query                       → 用户输入
sys.user_id                     → 用户 ID
sys.files                       → 上传文件
sys.history                     → 对话历史
env.XXX                         → 环境变量
{component_id@result.field}     → 嵌套访问
```

### 8.5 错误处理和超时

| 机制 | 说明 |
|------|------|
| exception_method | 处理方式（comment/goto） |
| exception_goto | 错误时跳转到指定组件 |
| exception_default_value | 错误时的默认值 |
| max_retries | 最大重试次数 |
| delay_after_error | 错误后延迟 |
| COMPONENT_EXEC_TIMEOUT | 全局超时（默认 10 分钟） |
| MAX_CONCURRENT_CHATS | 最大并发任务数（默认 10） |
| 任务取消 | Redis 键 `{task_id}-cancel` |

---

## 九、前端架构

### 9.1 技术栈

| 技术 | 版本 | 用途 |
|------|------|------|
| React | 18.2.0 | UI 框架 |
| TypeScript | - | 类型安全 |
| react-router | 7.10.1 | 路由 |
| Ant Design | 5.12.7 | UI 组件库 |
| @radix-ui | - | 无头 UI 组件 |
| @xyflow/react | 12.3.6 | 工作流可视化编辑 |
| zustand | 4.5.2 | 状态管理 |
| @tanstack/react-query | 5.40.0 | 数据请求 |
| tailwindcss | 3 | 样式 |
| @monaco-editor/react | - | 代码编辑器 |
| lexical | - | 富文本编辑器 |
| @antv/g2, @antv/g6 | - | 图表和图形可视化 |

### 9.2 应用结构

```
web/src/
├── components/          # 共享组件库 (40+)
│   ├── canvas/         # 画布组件
│   ├── api-service/    # API 服务层
│   ├── dynamic-form.tsx
│   └── document-preview/
├── pages/               # 页面
│   ├── agent/          # Agent 工作流编辑器 (核心)
│   │   ├── canvas/     # 画布编辑器 (XYFlow)
│   │   │   ├── node/   # 节点组件
│   │   │   └── edge/   # 连线组件
│   │   ├── form/       # 组件表单 (44 个)
│   │   ├── hooks/      # Agent hooks
│   │   ├── store/      # Zustand store
│   │   └── chat/       # 聊天界面
│   ├── agents/         # Agent 列表管理
│   ├── chat/           # 聊天页面
│   ├── dataset/        # 知识库管理
│   └── memory/         # 记忆管理
├── hooks/              # 全局 Hooks (27 个)
├── interfaces/         # TypeScript 类型定义
├── constants/          # 常量定义
├── utils/              # 工具函数
└── locales/            # 国际化 (6 种语言)
```

### 9.3 Agent 编辑器

核心功能：
- **XYFlow 画布** - 拖拽式工作流编辑
- **40+ 节点类型** - 对应后端所有组件
- **动态表单系统** - 44 个组件专用配置表单
- **实时调试** - SSE 日志流、节点执行状态
- **版本管理** - 工作流版本历史
- **全局变量** - 可视化变量管理
- **Webhook 配置** - 外部触发配置

### 9.4 状态管理

- **Zustand Store** - 图表数据、节点状态
- **React Context** - AgentFormContext、AgentInstanceContext、AgentChatContext
- **@tanstack/react-query** - 服务端数据缓存

### 9.5 国际化

支持 6 种语言：中文简体、中文繁体、英语、日语、韩语、葡萄牙语（巴西）

---

## 十、Python SDK

### 10.1 概述

路径：`sdk/python/ragflow_sdk/`

Python SDK 提供程序化访问 RAGFlow 所有功能的接口。

### 10.2 核心接口

```python
from ragflow_sdk import RAGFlow

# 初始化
rag = RAGFlow(api_key="your_key", base_url="http://localhost:9380")

# 知识库操作
dataset = rag.create_dataset(name="my_kb")
datasets = rag.list_datasets(page=1, page_size=10)

# 文档操作
doc = dataset.upload_documents(["file.pdf"])
dataset.async_parse_documents(["doc_id"])

# 分块操作
chunks = doc.list_chunks()
chunk.update(content="new content")

# 对话操作
chat = rag.create_chat(name="my_chat", dataset_ids=["kb_id"])
session = chat.create_session()

# Agent 操作
agent = rag.create_agent(name="my_agent")
session = agent.create_session()
```

### 10.3 SDK 模块

| 模块 | 功能 |
|------|------|
| RAGFlow | 主客户端（数据集、对话、Agent 管理） |
| Dataset | 知识库操作、文档管理 |
| Document | 文档操作、解析控制 |
| Chunk | 分块 CRUD |
| Chat | 对话配置和会话 |
| Agent | Agent 管理和会话 |
| Session | 对话/Agent 会话管理 |
| Memory | 记忆管理 |

通信方式：HTTP requests 库 + Bearer Token 认证 + 流式响应支持

---

## 十一、MCP 服务

### 11.1 概述

RAGFlow 实现了 Model Context Protocol (MCP) 服务器，允许外部 AI 应用通过 MCP 协议访问 RAGFlow 的知识库检索能力。

### 11.2 核心功能

| 功能 | 说明 |
|------|------|
| list_datasets | 列出所有可用知识库 |
| retrieval | 执行知识库检索查询 |
| 缓存管理 | 数据集/文档元数据缓存（32 条, TTL=300s） |

### 11.3 传输支持

- SSE（Server-Sent Events）
- Streamable HTTP

### 11.4 Agent 端 MCP 集成

Agent 组件可以通过 `MCPToolCallSession` 调用外部 MCP 服务：
- 异步 HTTP 客户端（httpx）
- 自动工具发现和调用

---

## 十二、部署与基础设施

### 12.1 部署选项

| 方式 | 适用场景 | 配置文件 |
|------|---------|---------|
| Docker Compose | 开发和小规模部署 | `docker/docker-compose.yml` |
| Kubernetes/Helm | 生产环境 | `helm/` |
| 混合部署 | CPU/GPU 自定义 | 环境变量控制 |

### 12.2 Docker Compose 服务

```yaml
# 核心服务
ragflow:          # 主应用（API + Nginx + TaskExecutor）
mysql:            # 关系数据库
redis (valkey):   # 缓存和消息队列
minio:            # 对象存储

# 向量数据库（选其一）
elasticsearch:    # 默认，端口 1200
opensearch:       # 替代，端口 1201
infinity:         # InfiniFlow 自研，端口 23817
oceanbase:        # 分布式数据库，端口 2881

# 可选服务
tei:              # Text Embeddings Inference（嵌入向量化）
sandbox:          # 代码执行沙箱（Python/Node.js）
```

### 12.3 环境变量配置

**核心配置** (`docker/.env`):

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DOC_ENGINE` | 向量数据库引擎 | elasticsearch |
| `DEVICE` | 运行设备 | cpu |
| `RAGFLOW_IMAGE` | Docker 镜像 | infiniflow/ragflow:v0.24.0 |
| `MYSQL_PASSWORD` | MySQL 密码 | infini_rag_flow |
| `REDIS_PASSWORD` | Redis 密码 | infini_rag_flow |
| `DOC_BULK_SIZE` | 文档批处理大小 | 4 |
| `EMBEDDING_BATCH_SIZE` | 嵌入批处理大小 | 16 |
| `THREAD_POOL_MAX_WORKERS` | 线程池大小 | 128 |
| `REGISTER_ENABLED` | 允许注册 | 1 |
| `SANDBOX_ENABLED` | 启用沙箱 | 1 |
| `MAX_CONTENT_LENGTH` | 最大上传大小 | 1GB |

**加密配置（可选）**：
```bash
RAGFLOW_CRYPTO_ENABLED=true
RAGFLOW_CRYPTO_ALGORITHM=aes-256-cbc   # 或 aes-128-cbc, sm4-cbc
RAGFLOW_CRYPTO_KEY=ragflow-crypto-key
```

### 12.4 配置文件

| 文件 | 用途 |
|------|------|
| `conf/service_conf.yaml.template` | 服务配置模板（环境变量替换） |
| `conf/llm_factories.json` | LLM 工厂配置（100+ 模型定义） |
| `conf/mapping.json` | Elasticsearch 索引映射 |
| `conf/infinity_mapping.json` | Infinity 向量库映射 |
| `conf/os_mapping.json` | OpenSearch 映射 |

### 12.5 启动控制

通过 `docker/entrypoint.sh` 参数控制：

```bash
--disable-webserver      # 禁用 Web 服务器
--disable-taskexecutor   # 禁用任务执行器
--disable-datasync       # 禁用数据同步
--enable-mcpserver       # 启用 MCP 服务器
--enable-adminserver     # 启用管理服务器
--init-superuser         # 初始化超级用户
```

Task Executor 分布式模式：
```bash
--consumer-no-beg=0 --consumer-no-end=5    # 消费者范围模式
--workers=3                                 # 固定工作线程模式
--host-id=hostname                          # 主机标识
```

### 12.6 Kubernetes 部署

Helm Chart 支持完整的 K8s 部署，可配置：
- 镜像仓库和版本
- 持久化存储（StorageClass）
- 资源请求和限制
- 向量数据库选择
- 密钥管理

### 12.7 构建流程

Dockerfile 多阶段构建：

| 阶段 | 用途 |
|------|------|
| base | Ubuntu 24.04 + Python 3.12 + Node.js 20 + 系统依赖 |
| deps | 预构建的模型和工具（HuggingFace、Tika 等） |
| builder | 安装 Python 依赖（uv）+ 编译前端（npm） |
| production | 最终运行镜像 |

支持国内镜像源加速（清华、淘宝等）。

---

## 十三、测试框架

### 13.1 测试结构

```
test/
├── testcases/
│   ├── test_web_api/       # Web API 集成测试
│   ├── test_http_api/      # HTTP API 测试
│   ├── test_sdk_api/       # Python SDK 测试
│   ├── test_admin_api/     # Admin API 测试
│   └── conftest.py         # 全局 Fixture
├── unit_test/              # 单元测试
└── unit/                   # 工具类测试
```

### 13.2 测试级别

| 标记 | 级别 | 说明 |
|------|------|------|
| p1 | 高优先级 | 烟雾测试 |
| p2 | 中优先级 | 核心功能测试 |
| p3 | 低优先级 | 完整功能测试 |

### 13.3 运行命令

```bash
python run_tests.py                  # 运行所有测试
python run_tests.py --level p2       # 指定级别
python run_tests.py --parallel       # 并行运行
python run_tests.py --coverage       # 覆盖率报告
python run_tests.py --test <file>    # 指定文件
```

### 13.4 测试依赖

pytest + pytest-asyncio + pytest-xdist（并行）+ pytest-cov（覆盖率）+ hypothesis（属性测试）

---

## 十四、安全机制

### 14.1 认证与授权

| 机制 | 说明 |
|------|------|
| JWT Token | Web 前端会话认证 |
| API Token | 第三方 API 访问 |
| OAuth2/OIDC | 第三方 SSO 集成（可选） |
| RBAC | 基于租户的角色控制（Owner/Admin/User） |

### 14.2 数据安全

| 机制 | 说明 |
|------|------|
| 密码加密 | werkzeug.security 哈希加密 |
| 数据加密 | AES-256-CBC / AES-128-CBC / SM4-CBC（可选） |
| 路径清理 | sanitize_path 防止路径遍历 |
| 参数验证 | @validate_request / @not_allowed_parameters |
| 敏感字段保护 | 禁止修改 id、tenant_id 等 |

### 14.3 代码执行安全

| 机制 | 说明 |
|------|------|
| 沙箱隔离 | Docker 容器隔离代码执行 |
| 内存限制 | SANDBOX_MAX_MEMORY=256m |
| 超时控制 | SANDBOX_TIMEOUT=10s |
| Seccomp | 可选系统调用限制 |

### 14.4 网络安全

| 机制 | 说明 |
|------|------|
| HTTPS | Nginx SSL/TLS 支持 |
| CORS | 跨域资源共享控制 |
| 请求大小限制 | MAX_CONTENT_LENGTH=1GB |
| 分布式锁 | Redis 防止并发冲突 |

---

## 附录

### A. 标准 API 响应格式

```json
{
    "code": 0,
    "message": "success",
    "data": {}
}
```

RetCode 枚举：
- 0: 成功
- 100: 数据错误
- 101: 认证错误
- 102: 操作错误
- 103: 服务器错误

### B. 存储后端支持

| 后端 | 说明 |
|------|------|
| MinIO | 默认对象存储 |
| Amazon S3 | AWS S3 兼容 |
| Aliyun OSS | 阿里云对象存储 |
| Azure Blob | Azure 存储 |
| Google Cloud Storage | GCS |
| OpenDAL | 统一存储接口 |
| 本地文件系统 | LocalFileStorage |

### C. 文档类型映射

| 扩展名 | FileType | 解析器 |
|--------|----------|--------|
| .pdf | PDF | RAGFlowPdfParser / PlainParser / VisionParser |
| .docx | DOCX | Word 解析器 |
| .xlsx/.xls/.csv | Excel | RAGFlowExcelParser |
| .pptx | PPT | PowerPoint 解析器 |
| .md | Markdown | 文本解析器 |
| .txt | Text | 文本解析器 |
| .jpg/.png/.bmp | Image | 视觉模型 + OCR |
| .mp3/.wav | Audio | ASR 转文本 |
| .mp4/.avi | Video | 多媒体处理 |
| .eml | Email | 邮件解析器 |

---

*文档版本: v0.24.0 | 生成日期: 2026-04-01*
