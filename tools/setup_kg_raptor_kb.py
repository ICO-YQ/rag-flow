#!/usr/bin/env python3
"""
RAGFlow 知识图谱 + RAPTOR（多跳）知识库配置脚本

此脚本用于：
1. 创建一个配置了知识图谱和 RAPTOR 的知识库
2. 上传文档并解析
3. 触发知识图谱和 RAPTOR 生成任务

使用方法：
  python tools/setup_kg_raptor_kb.py --api-key YOUR_API_KEY --base-url http://localhost:9380

获取 API Key：
  1. 启动 RAGFlow 服务
  2. 登录 RAGFlow Web UI (http://localhost)
  3. 进入设置 -> API Keys -> 创建新的 API Key
"""

import argparse
import os
import sys
import time
import json

# 添加项目根目录到 Python 路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(project_root, "sdk", "python"))

from ragflow_sdk import RAGFlow
from ragflow_sdk.modules.dataset import DataSet


def create_kg_raptor_dataset(
    rag: RAGFlow,
    name: str = "知识图谱多跳知识库",
    description: str = "配置了知识图谱和RAPTOR的多跳问答知识库",
    embedding_model: str = None,
):
    """
    创建一个带有知识图谱和 RAPTOR 配置的知识库

    配置说明：
    - 知识图谱 (GraphRAG): 用于多跳问答，提取实体和关系
    - RAPTOR: 递归聚类摘要，用于长文档的多跳推理

    默认使用 Light 方法（资源占用较少）
    """
    # parser_config 结构（根据 api/utils/api_utils.py 中的默认配置）
    parser_config = {
        # 基础解析配置
        "layout_recognize": "DeepDOC",
        "chunk_token_num": 512,
        "delimiter": "\n",
        "auto_keywords": 0,
        "auto_questions": 0,
        "html4excel": False,
        "topn_tags": 3,

        # RAPTOR 配置（多跳功能）
        "raptor": {
            "use_raptor": True,  # 启用 RAPTOR
            "prompt": "Please summarize the following paragraphs. Be careful with the numbers, do not make things up. Paragraphs as following:\n{cluster_content}\nThe above is the content you need to summarize.",
            "max_token": 256,     # 每个摘要块的最大 token 数
            "threshold": 0.1,     # 聚类相似度阈值
            "max_cluster": 64,    # 最大聚类数
            "random_seed": 0,
        },

        # 知识图谱配置
        "graphrag": {
            "use_graphrag": True,  # 启用知识图谱
            "entity_types": [
                "organization",  # 组织机构
                "person",        # 人物
                "geo",           # 地理位置location
                "event",         # 事件
                "category",      # 类别/概念
                "time",          # 时间
            ],
            "method": "light",     # 使用 Light 方法（资源占用少）
            "resolution": True,    # 启用实体消歧（合并相似实体）
            "community": True,     # 启用社区报告生成
        },
    }

    print(f"正在创建知识库: {name}")
    print(f"配置详情:")
    print(f"  - 知识图谱: 已启用 (method=light, entity_resolution=on, community_reports=on)")
    print(f"  - RAPTOR: 已启用 (max_token=256, threshold=0.1, max_cluster=64)")

    try:
        dataset = rag.create_dataset(
            name=name,
            description=description,
            embedding_model=embedding_model,
            chunk_method="naive",
            parser_config=parser_config,
        )
        print(f"\n✅ 知识库创建成功!")
        print(f"   ID: {dataset.id}")
        print(f"   名称: {dataset.name}")
        return dataset
    except Exception as e:
        print(f"\n❌ 创建知识库失败: {e}")
        raise


def upload_sample_documents(dataset: DataSet, doc_dir: str = None):
    """
    上传文档到知识库

    如果 doc_dir 未提供，将创建示例文档
    """
    if doc_dir and os.path.exists(doc_dir):
        # 上传指定目录的文档
        documents = []
        for filename in os.listdir(doc_dir):
            filepath = os.path.join(doc_dir, filename)
            if os.path.isfile(filepath):
                with open(filepath, "rb") as f:
                    documents.append({
                        "display_name": filename,
                        "blob": f.read()
                    })
        if documents:
            print(f"\n正在上传 {len(documents)} 个文档...")
            uploaded_docs = dataset.upload_documents(documents)
            print(f"✅ 已上传 {len(uploaded_docs)} 个文档")
            return uploaded_docs
    else:
        # 创建示例文档
        sample_content = """
# RAGFlow 知识图谱示例文档

## 公司简介

RAGFlow 是由 InfiniFlow 公司开发的开源 RAG（检索增强生成）引擎。
InfiniFlow 成立于 2024 年，总部位于中国北京。

## 产品特点

RAGFlow 基于深度文档理解技术，能够处理多种文档格式：
- PDF 文档解析
- OCR 光学字符识别
- 布局分析
- 表格提取

## 核心功能

### 知识图谱
知识图谱功能用于多跳问答场景，能够：
1. 提取文档中的实体（人物、组织、地点、事件等）
2. 建立实体之间的关系
3. 支持复杂的链式推理查询

### RAPTOR
RAPTOR（递归聚类摘要）用于长文档的多跳推理：
1. 对文档块进行语义聚类
2. 生成层级摘要结构
3. 支持从宏观到微观的多层次检索

## 技术架构

RAGFlow 采用以下技术栈：
- 后端: Python + Flask
- 前端: React + TypeScript
- 数据存储: MySQL + Elasticsearch/Infinity
- 向量存储: 支持多种向量数据库

## 使用场景

RAGFlow 适用于：
- 企业知识库管理
- 文档智能问答
- 多文档关联分析
- 复杂推理任务

## 版本历史

- v0.15.0: 首次引入知识图谱功能
- v0.22.0: 优化 GraphRAG 性能
- v0.24.0: 支持 LightRAG 方法
"""
        # 创建临时示例文件
        temp_file = "/tmp/sample_kg_doc.md"
        with open(temp_file, "w", encoding="utf-8") as f:
            f.write(sample_content)

        print("\n正在上传示例文档...")
        with open(temp_file, "rb") as f:
            uploaded_docs = dataset.upload_documents([
                {"display_name": "RAGFlow知识图谱示例.md", "blob": f.read()}
            ])
        print(f"✅ 已上传示例文档")
        os.remove(temp_file)
        return uploaded_docs


def parse_documents(dataset: DataSet, document_ids: list):
    """
    解析上传的文档
    """
    print("\n正在解析文档...")
    dataset.async_parse_documents(document_ids)

    # 等待解析完成
    print("等待文档解析完成...")
    max_wait = 300  # 最大等待时间（秒）
    start_time = time.time()

    while time.time() - start_time < max_wait:
        docs = dataset.list_documents()
        all_done = True
        for doc in docs:
            if doc.id in document_ids:
                status = doc.run if hasattr(doc, 'run') else 'UNKNOWN'
                print(f"  文档 {doc.name}: 状态={status}, chunk数={doc.chunk_count if hasattr(doc, 'chunk_count') else 0}")
                if status not in ['DONE', 'FAIL', 'CANCEL']:
                    all_done = False
        if all_done:
            print("✅ 所有文档解析完成")
            break
        time.sleep(5)

    return docs


def trigger_kg_generation(rag: RAGFlow, dataset: DataSet):
    """
    触发知识图谱生成任务

    注意: 需要通过 HTTP API 调用，SDK 可能不支持此功能
    """
    print("\n触发知识图谱生成...")
    # 通过 HTTP API 触发
    try:
        res = rag.post(f"/kb/run_graphrag", {"kb_id": dataset.id})
        res_json = res.json()
        if res_json.get("code") == 0:
            task_id = res_json.get("data", {}).get("graphrag_task_id")
            print(f"✅ 知识图谱任务已启动, task_id: {task_id}")
            return task_id
        else:
            print(f"⚠️ 无法启动知识图谱任务: {res_json.get('message')}")
    except Exception as e:
        print(f"⚠️ 触发知识图谱失败: {e}")
        print("   请在 RAGFlow Web UI 中手动触发:")
        print(f"   1. 进入知识库 '{dataset.name}' 的 Files 页面")
        print(f"   2. 点击 'Generate' -> 'Knowledge graph'")
    return None


def trigger_raptor_generation(rag: RAGFlow, dataset: DataSet):
    """
    触发 RAPTOR 生成任务
    """
    print("\n触发 RAPTOR 生成...")
    try:
        res = rag.post(f"/kb/run_raptor", {"kb_id": dataset.id})
        res_json = res.json()
        if res_json.get("code") == 0:
            task_id = res_json.get("data", {}).get("raptor_task_id")
            print(f"✅ RAPTOR 任务已启动, task_id: {task_id}")
            return task_id
        else:
            print(f"⚠️ 无法启动 RAPTOR 任务: {res_json.get('message')}")
    except Exception as e:
        print(f"⚠️ 触发 RAPTOR 失败: {e}")
        print("   请在 RAGFlow Web UI 中手动触发:")
        print(f"   1. 进入知识库 '{dataset.name}' 的 Files 页面")
        print(f"   2. 点击 'Generate' -> 'RAPTOR'")
    return None


def create_chat_with_kg(rag: RAGFlow, dataset: DataSet, name: str = "多跳问答助手"):
    """
    创建一个使用知识图谱的聊天助手
    """
    print(f"\n创建聊天助手: {name}")
    try:
        chat = rag.create_chat(
            name=name,
            dataset_ids=[dataset.id],
        )
        print(f"✅ 聊天助手创建成功, ID: {chat.id}")
        print("\n使用说明:")
        print("  在聊天设置中开启 'Use knowledge graph' 开关")
        print("  或在智能体的检索组件中开启知识图谱")
        return chat
    except Exception as e:
        print(f"⚠️ 创建聊天助手失败: {e}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description="配置 RAGFlow 知识图谱和 RAPTOR 知识库",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 使用 API Key 创建知识库
  python tools/setup_kg_raptor_kb.py --api-key ragflow-xxx --base-url http://127.0.0.1:9223

  # 指定嵌入模型
  python tools/setup_kg_raptor_kb.py --api-key ragflow-xxx --embedding-model BAAI/bge-m3

  # 上传指定目录的文档
  python tools/setup_kg_raptor_kb.py --api-key ragflow-xxx --doc-dir /path/to/documents

注意:
  1. 需要先启动 RAGFlow 服务
  2. 需要在 Web UI 中获取 API Key
  3. 需要配置系统默认的聊天模型（用于知识图谱生成）
        """
    )
    parser.add_argument("--api-key", required=True, help="RAGFlow API Key")
    parser.add_argument("--base-url", default="http://127.0.0.1:9223", help="RAGFlow API 地址")
    parser.add_argument("--name", default="知识图谱多跳知识库", help="知识库名称")
    parser.add_argument("--description", default="配置了知识图谱和RAPTOR的多跳问答知识库", help="知识库描述")
    parser.add_argument("--embedding-model", default=None, help="嵌入模型 ID")
    parser.add_argument("--doc-dir", default=None, help="文档目录路径")
    parser.add_argument("--skip-upload", action="store_true", help="跳过文档上传")
    parser.add_argument("--skip-parse", action="store_true", help="跳过文档解析")

    args = parser.parse_args()

    # 初始化 RAGFlow 客户端
    print(f"\n连接 RAGFlow 服务: {args.base_url}")
    rag = RAGFlow(api_key=args.api_key, base_url=args.base_url)

    # 创建知识库
    dataset = create_kg_raptor_dataset(
        rag=rag,
        name=args.name,
        description=args.description,
        embedding_model=args.embedding_model,
    )

    # 上传文档
    if not args.skip_upload:
        docs = upload_sample_documents(dataset, args.doc_dir)
        if docs and not args.skip_parse:
            document_ids = [d.id for d in docs]
            parse_documents(dataset, document_ids)

    # 触发知识图谱和 RAPTOR 生成
    trigger_kg_generation(rag, dataset)
    trigger_raptor_generation(rag, dataset)

    # 创建聊天助手
    create_chat_with_kg(rag, dataset)

    print("\n" + "="*60)
    print("配置完成!")
    print("="*60)
    print(f"\n知识库信息:")
    print(f"  - ID: {dataset.id}")
    print(f"  - 名称: {dataset.name}")
    print(f"\n下一步操作:")
    print("  1. 在 Web UI 中查看知识库配置")
    print("  2. 等待知识图谱和 RAPTOR 生成完成")
    print("  3. 在聊天或智能体中开启 'Use knowledge graph'")
    print("  4. 开始多跳问答测试")
    print("\n示例多跳问题:")
    print("  - 'RAGFlow 是哪家公司开发的？该公司成立于哪年？'")
    print("  - '知识图谱和 RAPTOR 都支持什么功能？它们有什么区别？'")


if __name__ == "__main__":
    main()