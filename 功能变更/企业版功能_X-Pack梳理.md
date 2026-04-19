# RAGFlow v0.24.0 X-Pack / 企业版功能梳理

> 梳理日期: 2026-04-01 | 基于 RAGFlow v0.24.0 + Elasticsearch 8.11.3

---

## 一、概述

RAGFlow 使用 Elasticsearch 8.11.3 作为默认的文档向量存储引擎，并启用了部分 **X-Pack** 功能。Elasticsearch 从 7.x 起将 X-Pack 合并到默认发行版中，但部分高级功能仍需 **付费许可证**（Gold / Platinum / Enterprise）。

本文档梳理 RAGFlow 当前实际使用的 X-Pack 功能，区分免费（Basic）和付费层级，帮助评估许可合规性。

---

## 二、当前使用的 X-Pack 功能

### 2.1 X-Pack Security（安全模块）

**配置位置**: `docker/docker-compose-base.yml:16-18`

```yaml
- xpack.security.enabled=true
- xpack.security.http.ssl.enabled=false
- xpack.security.transport.ssl.enabled=false
```

**使用详情**:

| 功能 | 使用情况 | 许可级别 | 说明 |
|------|---------|---------|------|
| **Basic Authentication** | 已使用 | Basic (免费) | 用户名密码认证访问 ES |
| **原生用户管理** | 已使用 | Basic (免费) | `ELASTIC_PASSWORD` 配置内置 elastic 用户 |
| **HTTP 基本认证** | 已使用 | Basic (免费) | `basic_auth=(username, password)` |
| HTTPS/TLS (HTTP层) | 已禁用 | Basic (免费) | `xpack.security.http.ssl.enabled=false` |
| TLS (传输层) | 已禁用 | Basic (免费) | `xpack.security.transport.ssl.enabled=false` |
| RBAC (角色访问控制) | 未使用 | Basic (免费) | 仅用单一 elastic 超级用户 |
| API Key 认证 | 文档中提及 | Basic (免费) | ES_Kibana访问指南中有示例 |
| 字段级安全 | 未使用 | **Platinum (付费)** | - |
| 文档级安全 | 未使用 | **Platinum (付费)** | - |
| IP 过滤 | 未使用 | **Gold (付费)** | - |
| 审计日志 | 未使用 | **Gold (付费)** | - |
| SSO (SAML/OIDC) | 未使用 | **Platinum (付费)** | - |

**连接代码**: `common/doc_store/es_conn_pool.py`

```python
basic_auth=(self.ES_CONFIG["username"], self.ES_CONFIG["password"])
verify_certs=self.ES_CONFIG.get("verify_certs", False)
```

### 2.2 KNN 向量搜索

**配置位置**: `conf/mapping.json:159-199`

```json
{
  "match": "*_1024_vec",
  "mapping": {
    "type": "dense_vector",
    "index": true,
    "similarity": "cosine",
    "dims": 1024
  }
}
```

**使用详情**:

| 功能 | 使用情况 | 许可级别 | 说明 |
|------|---------|---------|------|
| **dense_vector 字段类型** | 已使用 | Basic (免费) | 存储文本嵌入向量 |
| **KNN 近似搜索** | 已使用 | Basic (免费) | `s.knn()` 余弦相似度搜索 |
| 支持维度: 512/768/1024/1536 | 已使用 | Basic (免费) | 动态模板 `*_{dim}_vec` |

**搜索代码**: `rag/utils/es_conn.py:106`

```python
s = s.knn(m.vector_column_name,
          query_vector=list(m.embedding_data),
          k=m.topn,
          num_candidates=m.topn * 2,
          similarity=m.extra_options.get("similarity", 0.1))
```

### 2.3 Rank Feature 查询

**配置位置**: `conf/mapping.json:143-156`

```json
{ "match": "*_fea",  "mapping": { "type": "rank_feature" } },
{ "match": "*_feas", "mapping": { "type": "rank_features" } }
```

**使用详情**:

| 功能 | 使用情况 | 许可级别 | 说明 |
|------|---------|---------|------|
| **rank_feature 字段** | 已使用 | Basic (免费) | PageRank 分数存储 |
| **rank_features 字段** | 已使用 | Basic (免费) | 标签特征 (tag_fld) 存储 |
| **rank_feature 查询** | 已使用 | Basic (免费) | 搜索时对标签加权提升 |

**搜索代码**: `rag/utils/es_conn.py:114-118`

```python
if bool_query and rank_feature:
    for fld, sc in rank_feature.items():
        bool_query.should.append(
            Q("rank_feature", field=fld, linear={}, boost=sc)
        )
```

### 2.4 Kibana（可选）

**配置位置**: `docker/.env:57-61`

| 功能 | 使用情况 | 许可级别 | 说明 |
|------|---------|---------|------|
| Kibana 可视化 | 可选启用 | Basic (免费) | 需手动配置 COMPOSE_PROFILES |
| Enrollment Token | 文档提及 | Basic (免费) | `elasticsearch-create-enrollment-token` |

---

## 三、未使用但值得关注的 X-Pack 功能

以下是 Elasticsearch X-Pack 提供但 RAGFlow 当前未使用的功能：

### 3.1 免费功能（Basic 许可，可直接使用）

| 功能 | 说明 | 潜在用途 |
|------|------|---------|
| Index Lifecycle Management (ILM) | 索引生命周期管理 | 自动管理旧索引、清理过期数据 |
| Snapshot & Restore | 索引快照和恢复 | 数据备份和灾难恢复 |
| Monitoring (基础) | 集群监控 | 监控 ES 集群健康状态 |
| Data Streams | 数据流 | 时序日志存储 |
| Frozen Tier | 冻结层 | 低成本存储不常访问的旧知识库 |

### 3.2 付费功能（Gold / Platinum / Enterprise）

| 功能 | 许可级别 | 说明 | RAGFlow 是否需要 |
|------|---------|------|----------------|
| Machine Learning | **Platinum** | ES 内置 ML 模型推理 | 不需要（RAGFlow 自有 LLM 集成） |
| Graph Exploration | **Platinum** | 图形关系探索 | 不需要（RAGFlow 自有 GraphRAG） |
| Watcher (告警) | **Gold** | 条件触发告警 | 可选，生产环境可考虑 |
| Cross-Cluster Replication | **Platinum** | 跨集群复制 | 高可用部署可考虑 |
| Searchable Snapshots | **Enterprise** | 可搜索快照 | 大规模部署可考虑 |
| 字段/文档级安全 | **Platinum** | 细粒度数据权限 | 多租户隔离可考虑 |
| SAML/OIDC SSO | **Platinum** | 企业 SSO 集成 | 企业部署可考虑 |
| 审计日志 | **Gold** | 安全审计 | 合规要求可考虑 |
| EQL (事件查询语言) | **Basic** | 事件序列查询 | 不需要 |

---

## 四、OpenSearch 对应功能（替代方案）

RAGFlow 同时支持 OpenSearch 作为替代引擎。OpenSearch 是 ES 的开源分支，所有安全和高级功能均 **免费**。

**配置位置**: `docker/docker-compose-base.yml:36-53`

```yaml
opensearch01:
  environment:
    - plugins.security.disabled=false
    - plugins.security.ssl.http.enabled=false
    - plugins.security.ssl.transport.enabled=true
```

| ES X-Pack 功能 | OpenSearch 对应 | 是否免费 |
|---------------|----------------|---------|
| X-Pack Security | Security Plugin | 免费 |
| KNN 搜索 | k-NN Plugin | 免费 |
| Machine Learning | ML Commons | 免费 |
| 告警 | Alerting Plugin | 免费 |
| 审计日志 | Audit Logs | 免费 |
| 跨集群复制 | Cross-Cluster Replication | 免费 |
| Index Management | Index State Management | 免费 |

---

## 五、许可合规性评估

### 5.1 当前使用的功能均在 Basic (免费) 许可范围内

| 功能 | 许可状态 |
|------|---------|
| xpack.security（基本认证） | Basic - 免费 |
| dense_vector + KNN 搜索 | Basic - 免费 |
| rank_feature / rank_features | Basic - 免费 |
| Kibana（基础可视化） | Basic - 免费 |

**结论**: RAGFlow v0.24.0 当前 **不需要付费的 Elasticsearch 许可证**。所有使用的 X-Pack 功能均包含在 Basic（免费）层级中。

### 5.2 如需使用付费功能的场景

| 场景 | 所需许可 | 替代方案 |
|------|---------|---------|
| 多租户数据隔离（ES 层面） | Platinum | 切换 OpenSearch（免费）或应用层隔离（当前方式） |
| 企业 SSO（ES 层面） | Platinum | 在 RAGFlow API 层实现 OAuth/OIDC（已支持） |
| 集群监控告警 | Gold | Prometheus + Grafana（开源）|
| 数据审计 | Gold | 应用层日志（RAGFlow 已有 pipeline_log） |
| 跨区域复制 | Platinum | 切换 OpenSearch（免费支持 CCR） |

---

## 六、配置文件参考

### 6.1 ES 安全配置入口

| 文件 | 行号 | 配置 |
|------|------|------|
| `docker/docker-compose-base.yml` | 16 | `xpack.security.enabled=true` |
| `docker/docker-compose-base.yml` | 17 | `xpack.security.http.ssl.enabled=false` |
| `docker/docker-compose-base.yml` | 18 | `xpack.security.transport.ssl.enabled=false` |
| `docker/.env` | 42 | `ELASTIC_PASSWORD=infini_rag_flow` |
| `docker/.env` | 31 | `STACK_VERSION=8.11.3` |
| `helm/templates/elasticsearch-config.yaml` | 10-12 | Helm 版本相同配置 |

### 6.2 ES 连接认证代码

| 文件 | 说明 |
|------|------|
| `common/doc_store/es_conn_pool.py` | `basic_auth` 认证参数 |
| `common/doc_store/es_conn_base.py` | ES 连接基类 |
| `rag/utils/es_conn.py` | ES 搜索实现（KNN + rank_feature） |

### 6.3 向量索引映射

| 文件 | 说明 |
|------|------|
| `conf/mapping.json` | ES 动态模板（dense_vector、rank_feature 等） |
| `conf/infinity_mapping.json` | Infinity 向量库映射 |
| `conf/os_mapping.json` | OpenSearch 映射 |

---

## 七、建议

1. **当前状态安全**: 所有 X-Pack 功能均在免费 Basic 许可内，无合规风险
2. **生产环境建议**: 启用 TLS（`xpack.security.http.ssl.enabled=true`），当前为 false
3. **成本敏感场景**: 如需高级安全功能（SSO、审计等），可考虑切换到 OpenSearch（全部免费）
4. **密码安全**: 默认密码 `infini_rag_flow` 必须在生产环境更改

---

*文档版本: v1.0 | 基于 RAGFlow v0.24.0 + Elasticsearch 8.11.3*
