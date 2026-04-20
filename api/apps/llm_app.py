#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import asyncio
import logging
import json
import os
import httpx
from quart import request

from api.apps import login_required, current_user
from api.db.services.tenant_llm_service import LLMFactoriesService, TenantLLMService
from api.db.services.llm_service import LLMService
from api.utils.api_utils import get_allowed_llm_factories, get_data_error_result, get_json_result, get_request_json, server_error_response, validate_request
from common.constants import StatusEnum, LLMType
from api.db.db_models import TenantLLM
from rag.utils.base64_image import test_image
from rag.llm import EmbeddingModel, ChatModel, RerankModel, CvModel, TTSModel, OcrModel, Seq2txtModel


# Tongyi-Qianwen (阿里云百炼) 默认 base URL
TONGYI_DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


async def fetch_tongyi_models(api_key: str, base_url: str = None) -> list:
    """
    从阿里云百炼 API 获取所有可用的模型列表

    Args:
        api_key: 阿里云百炼 API Key
        base_url: API base URL (可选，默认使用 Tongyi 默认 URL)

    Returns:
        list: 模型列表，每个模型包含 id, type 等信息
    """
    if not base_url:
        base_url = TONGYI_DEFAULT_BASE_URL

    models_url = f"{base_url.rstrip('/')}/models"

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                models_url,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                }
            )

            if response.status_code != 200:
                logging.warning(f"Failed to fetch Tongyi models: {response.status_code} - {response.text}")
                return []

            data = response.json()
            models = []

            # 解析返回的模型列表
            if "data" in data:
                for model in data["data"]:
                    model_id = model.get("id", "")
                    if model_id:
                        # 根据模型名称推断模型类型
                        model_type = infer_tongyi_model_type(model_id)
                        models.append({
                            "id": model_id,
                            "type": model_type,
                            "owned_by": model.get("owned_by", "alibaba"),
                            "object": model.get("object", "model")
                        })

            logging.info(f"Fetched {len(models)} models from Tongyi-Qianwen API")
            return models

    except Exception as e:
        logging.exception(f"Error fetching Tongyi models: {e}")
        return []


def infer_tongyi_model_type(model_id: str) -> str:
    """
    根据模型名称推断模型类型

    Args:
        model_id: 模型 ID/名称

    Returns:
        str: 模型类型 (chat, embedding, rerank, image2text, speech2text, tts)
    """
    # Embedding 模型
    embedding_keywords = ["embedding", "text-embedding"]
    if any(kw in model_id.lower() for kw in embedding_keywords):
        return LLMType.EMBEDDING.value

    # Rerank 模型
    rerank_keywords = ["rerank", "gte-rerank"]
    if any(kw in model_id.lower() for kw in rerank_keywords):
        return LLMType.RERANK.value

    # TTS 模型
    tts_keywords = ["tts", "sambert", "speech-synthesis", "cosyvoice"]
    if any(kw in model_id.lower() for kw in tts_keywords):
        return LLMType.TTS.value

    # Speech2Text 模型
    speech2text_keywords = ["asr", "speech", "audio", "transcribe"]
    if any(kw in model_id.lower() for kw in speech2text_keywords):
        return LLMType.SPEECH2TEXT.value

    # Image2Text / VL 模型
    vl_keywords = ["vl", "vision", "image", "qwen-vl"]
    if any(kw in model_id.lower() for kw in vl_keywords):
        return LLMType.IMAGE2TEXT.value

    # 默认为 Chat 模型
    return LLMType.CHAT.value


@manager.route("/factories", methods=["GET"])  # noqa: F821
@login_required
def factories():
    try:
        fac = get_allowed_llm_factories()
        fac = [f.to_dict() for f in fac if f.name not in ["Youdao", "FastEmbed", "BAAI", "Builtin"]]
        llms = LLMService.get_all()
        mdl_types = {}
        for m in llms:
            if m.status != StatusEnum.VALID.value:
                continue
            if m.fid not in mdl_types:
                mdl_types[m.fid] = set([])
            mdl_types[m.fid].add(m.model_type)
        for f in fac:
            f["model_types"] = list(
                mdl_types.get(
                    f["name"],
                    [LLMType.CHAT, LLMType.EMBEDDING, LLMType.RERANK, LLMType.IMAGE2TEXT, LLMType.SPEECH2TEXT, LLMType.TTS, LLMType.OCR],
                )
            )

        return get_json_result(data=fac)
    except Exception as e:
        return server_error_response(e)


@manager.route("/set_api_key", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory", "api_key")
async def set_api_key():
    req = await get_request_json()
    # test if api key works
    chat_passed, embd_passed, rerank_passed = False, False, False
    factory = req["llm_factory"]
    extra = {"provider": factory}
    timeout_seconds = int(os.environ.get("LLM_TIMEOUT_SECONDS", 10))
    msg = ""
    for llm in LLMService.query(fid=factory):
        if not embd_passed and llm.model_type == LLMType.EMBEDDING.value:
            assert factory in EmbeddingModel, f"Embedding model from {factory} is not supported yet."
            mdl = EmbeddingModel[factory](req["api_key"], llm.llm_name, base_url=req.get("base_url"))
            try:
                arr, tc = await asyncio.wait_for(
                    asyncio.to_thread(mdl.encode, ["Test if the api key is available"]),
                    timeout=timeout_seconds,
                )
                if len(arr[0]) == 0:
                    raise Exception("Fail")
                embd_passed = True
            except Exception as e:
                msg += f"\nFail to access embedding model({llm.llm_name}) using this api key." + str(e)
        elif not chat_passed and llm.model_type == LLMType.CHAT.value:
            assert factory in ChatModel, f"Chat model from {factory} is not supported yet."
            mdl = ChatModel[factory](req["api_key"], llm.llm_name, base_url=req.get("base_url"), **extra)
            try:
                m, tc = await asyncio.wait_for(
                    mdl.async_chat(
                        None,
                        [{"role": "user", "content": "Hello! How are you doing!"}],
                        {"temperature": 0.9, "max_tokens": 50},
                    ),
                    timeout=timeout_seconds,
                )
                if m.find("**ERROR**") >= 0:
                    raise Exception(m)
                chat_passed = True
            except Exception as e:
                msg += f"\nFail to access model({llm.fid}/{llm.llm_name}) using this api key." + str(e)
        elif not rerank_passed and llm.model_type == LLMType.RERANK.value:
            assert factory in RerankModel, f"Re-rank model from {factory} is not supported yet."
            mdl = RerankModel[factory](req["api_key"], llm.llm_name, base_url=req.get("base_url"))
            try:
                arr, tc = await asyncio.wait_for(
                    asyncio.to_thread(mdl.similarity, "What's the weather?", ["Is it sunny today?"]),
                    timeout=timeout_seconds,
                )
                if len(arr) == 0 or tc == 0:
                    raise Exception("Fail")
                rerank_passed = True
                logging.debug(f"passed model rerank {llm.llm_name}")
            except Exception as e:
                msg += f"\nFail to access model({llm.fid}/{llm.llm_name}) using this api key." + str(e)
        if any([embd_passed, chat_passed, rerank_passed]):
            msg = ""
            break

    if req.get("verify", False):
        return get_json_result(data={"message": msg, "success": len(msg.strip())==0})
    
    if msg:
        return get_data_error_result(message=msg)

    llm_config = {"api_key": req["api_key"], "api_base": req.get("base_url", "")}
    for n in ["model_type", "llm_name"]:
        if n in req:
            llm_config[n] = req[n]

    for llm in LLMService.query(fid=factory):
        llm_config["max_tokens"] = llm.max_tokens
        if not TenantLLMService.filter_update([TenantLLM.tenant_id == current_user.id, TenantLLM.llm_factory == factory, TenantLLM.llm_name == llm.llm_name], llm_config):
            TenantLLMService.save(
                tenant_id=current_user.id,
                llm_factory=factory,
                llm_name=llm.llm_name,
                model_type=llm.model_type,
                api_key=llm_config["api_key"],
                api_base=llm_config["api_base"],
                max_tokens=llm_config["max_tokens"],
            )

    return get_json_result(data=True)


@manager.route("/add_llm", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory")
async def add_llm():
    req = await get_request_json()
    factory = req["llm_factory"]
    api_key = req.get("api_key", "x")
    llm_name = req.get("llm_name")
    timeout_seconds = int(os.environ.get("LLM_TIMEOUT_SECONDS", 10))

    if factory not in [f.name for f in get_allowed_llm_factories()]:
        return get_data_error_result(message=f"LLM factory {factory} is not allowed")

    def apikey_json(keys):
        nonlocal req
        return json.dumps({k: req.get(k, "") for k in keys})

    if factory == "VolcEngine":
        # For VolcEngine, due to its special authentication method
        # Assemble ark_api_key endpoint_id into api_key
        api_key = apikey_json(["ark_api_key", "endpoint_id"])

    elif factory == "Tencent Cloud":
        req["api_key"] = apikey_json(["tencent_cloud_sid", "tencent_cloud_sk"])
        return await set_api_key()

    elif factory == "Bedrock":
        # For Bedrock, due to its special authentication method
        # Assemble bedrock_ak, bedrock_sk, bedrock_region
        api_key = apikey_json(["auth_mode", "bedrock_ak", "bedrock_sk", "bedrock_region", "aws_role_arn"])

    elif factory == "LocalAI":
        llm_name += "___LocalAI"

    elif factory == "HuggingFace":
        llm_name += "___HuggingFace"

    elif factory == "OpenAI-API-Compatible":
        llm_name += "___OpenAI-API"

    elif factory == "VLLM":
        llm_name += "___VLLM"

    elif factory == "XunFei Spark":
        if req["model_type"] == "chat":
            api_key = req.get("spark_api_password", "")
        elif req["model_type"] == "tts":
            api_key = apikey_json(["spark_app_id", "spark_api_secret", "spark_api_key"])

    elif factory == "BaiduYiyan":
        api_key = apikey_json(["yiyan_ak", "yiyan_sk"])

    elif factory == "Fish Audio":
        api_key = apikey_json(["fish_audio_ak", "fish_audio_refid"])

    elif factory == "Google Cloud":
        api_key = apikey_json(["google_project_id", "google_region", "google_service_account_key"])

    elif factory == "Azure-OpenAI":
        api_key = apikey_json(["api_key", "api_version"])

    elif factory == "OpenRouter":
        api_key = apikey_json(["api_key", "provider_order"])

    elif factory == "MinerU":
        api_key = apikey_json(["api_key", "provider_order"])

    elif factory == "PaddleOCR":
        api_key = apikey_json(["api_key", "provider_order"])

    llm = {
        "tenant_id": current_user.id,
        "llm_factory": factory,
        "model_type": req["model_type"],
        "llm_name": llm_name,
        "api_base": req.get("api_base", ""),
        "api_key": api_key,
        "max_tokens": req.get("max_tokens"),
    }

    msg = ""
    mdl_nm = llm["llm_name"].split("___")[0]
    extra = {"provider": factory}
    model_type = llm["model_type"]
    model_api_key = llm["api_key"]
    model_base_url = llm.get("api_base", "")
    match model_type:
        case LLMType.EMBEDDING.value:
            assert factory in EmbeddingModel, f"Embedding model from {factory} is not supported yet."
            mdl = EmbeddingModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
            try:
                arr, tc = await asyncio.wait_for(
                    asyncio.to_thread(mdl.encode, ["Test if the api key is available"]),
                    timeout=timeout_seconds,
                )
                if len(arr[0]) == 0:
                    raise Exception("Fail")
            except Exception as e:
                msg += f"\nFail to access embedding model({mdl_nm})." + str(e)
        case LLMType.CHAT.value:
            assert factory in ChatModel, f"Chat model from {factory} is not supported yet."
            mdl = ChatModel[factory](
                key=model_api_key,
                model_name=mdl_nm,
                base_url=model_base_url,
                **extra,
            )
            try:
                m, tc = await asyncio.wait_for(
                    mdl.async_chat(
                        None,
                        [{"role": "user", "content": "Hello! How are you doing!"}],
                        {"temperature": 0.9},
                    ),
                    timeout=timeout_seconds,
                )
                if not tc and m.find("**ERROR**:") >= 0:
                    raise Exception(m)
            except Exception as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)

        case LLMType.RERANK.value:
            assert factory in RerankModel, f"RE-rank model from {factory} is not supported yet."
            try:
                mdl = RerankModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
                arr, tc = await asyncio.wait_for(
                    asyncio.to_thread(mdl.similarity, "Hello~ RAGFlower!", ["Hi, there!", "Ohh, my friend!"]),
                    timeout=timeout_seconds,
                )
                if len(arr) == 0:
                    raise Exception("Not known.")
            except KeyError:
                msg += f"{factory} dose not support this model({factory}/{mdl_nm})"
            except Exception as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)

        case LLMType.IMAGE2TEXT.value:
            assert factory in CvModel, f"Image to text model from {factory} is not supported yet."
            mdl = CvModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
            try:
                image_data = test_image
                m, tc = await asyncio.wait_for(
                    asyncio.to_thread(mdl.describe, image_data),
                    timeout=timeout_seconds,
                )
                if not tc and m.find("**ERROR**:") >= 0:
                    raise Exception(m)
            except Exception as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)
        case LLMType.TTS.value:
            assert factory in TTSModel, f"TTS model from {factory} is not supported yet."
            mdl = TTSModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
            try:
                def drain_tts():
                    for _ in mdl.tts("Hello~ RAGFlower!"):
                        pass

                await asyncio.wait_for(
                    asyncio.to_thread(drain_tts),
                    timeout=timeout_seconds,
                )
            except RuntimeError as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)
        case LLMType.OCR.value:
            assert factory in OcrModel, f"OCR model from {factory} is not supported yet."
            try:
                mdl = OcrModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
                ok, reason = await asyncio.wait_for(
                    asyncio.to_thread(mdl.check_available),
                    timeout=timeout_seconds,
                )
                if not ok:
                    raise RuntimeError(reason or "Model not available")
            except Exception as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)
        case LLMType.SPEECH2TEXT.value:
            assert factory in Seq2txtModel, f"Speech model from {factory} is not supported yet."
            try:
                mdl = Seq2txtModel[factory](key=model_api_key, model_name=mdl_nm, base_url=model_base_url)
                # TODO: check the availability
            except Exception as e:
                msg += f"\nFail to access model({factory}/{mdl_nm})." + str(e)
        case _:
            raise RuntimeError(f"Unknown model type: {model_type}")

    if req.get("verify", False):
        return get_json_result(data={"message": msg, "success": len(msg.strip()) == 0})
    
    if msg:
        return get_data_error_result(message=msg)

    if not TenantLLMService.filter_update([TenantLLM.tenant_id == current_user.id, TenantLLM.llm_factory == factory, TenantLLM.llm_name == llm["llm_name"]], llm):
        TenantLLMService.save(**llm)

    return get_json_result(data=True)


@manager.route("/delete_llm", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory", "llm_name")
async def delete_llm():
    req = await get_request_json()
    TenantLLMService.filter_delete([TenantLLM.tenant_id == current_user.id, TenantLLM.llm_factory == req["llm_factory"], TenantLLM.llm_name == req["llm_name"]])
    return get_json_result(data=True)


@manager.route("/enable_llm", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory", "llm_name")
async def enable_llm():
    req = await get_request_json()
    TenantLLMService.filter_update(
        [TenantLLM.tenant_id == current_user.id, TenantLLM.llm_factory == req["llm_factory"], TenantLLM.llm_name == req["llm_name"]], {"status": str(req.get("status", "1"))}
    )
    return get_json_result(data=True)


@manager.route("/delete_factory", methods=["POST"])  # noqa: F821
@login_required
@validate_request("llm_factory")
async def delete_factory():
    req = await get_request_json()
    TenantLLMService.filter_delete([TenantLLM.tenant_id == current_user.id, TenantLLM.llm_factory == req["llm_factory"]])
    return get_json_result(data=True)


@manager.route("/my_llms", methods=["GET"])  # noqa: F821
@login_required
def my_llms():
    try:
        TenantLLMService.ensure_mineru_from_env(current_user.id)
        include_details = request.args.get("include_details", "false").lower() == "true"

        if include_details:
            res = {}
            objs = TenantLLMService.query(tenant_id=current_user.id)
            factories = LLMFactoriesService.query(status=StatusEnum.VALID.value)

            for o in objs:
                o_dict = o.to_dict()
                factory_tags = None
                for f in factories:
                    if f.name == o_dict["llm_factory"]:
                        factory_tags = f.tags
                        break

                if o_dict["llm_factory"] not in res:
                    res[o_dict["llm_factory"]] = {"tags": factory_tags, "llm": []}

                res[o_dict["llm_factory"]]["llm"].append(
                    {
                        "type": o_dict["model_type"],
                        "name": o_dict["llm_name"],
                        "used_token": o_dict["used_tokens"],
                        "api_base": o_dict["api_base"] or "",
                        "max_tokens": o_dict["max_tokens"] or 8192,
                        "status": o_dict["status"] or "1",
                    }
                )
        else:
            res = {}
            for o in TenantLLMService.get_my_llms(current_user.id):
                if o["llm_factory"] not in res:
                    res[o["llm_factory"]] = {"tags": o["tags"], "llm": []}
                res[o["llm_factory"]]["llm"].append({"type": o["model_type"], "name": o["llm_name"], "used_token": o["used_tokens"], "status": o["status"]})

        return get_json_result(data=res)
    except Exception as e:
        return server_error_response(e)


@manager.route("/list", methods=["GET"])  # noqa: F821
@login_required
async def list_app():
    self_deployed = ["FastEmbed", "Ollama", "Xinference", "LocalAI", "LM-Studio", "GPUStack"]
    weighted = []
    model_type = request.args.get("model_type")
    tenant_id = current_user.id
    try:
        TenantLLMService.ensure_mineru_from_env(tenant_id)
        objs = TenantLLMService.query(tenant_id=tenant_id)
        facts = set([o.to_dict()["llm_factory"] for o in objs if o.api_key and o.status == StatusEnum.VALID.value])
        status = {(o.llm_name + "@" + o.llm_factory) for o in objs if o.status == StatusEnum.VALID.value}
        llms = LLMService.get_all()
        llms = [m.to_dict() for m in llms if m.status == StatusEnum.VALID.value and m.fid not in weighted and (m.fid == "Builtin" or (m.llm_name + "@" + m.fid) in status)]
        for m in llms:
            m["available"] = m["fid"] in facts or m["llm_name"].lower() == "flag-embedding" or m["fid"] in self_deployed
            if "tei-" in os.getenv("COMPOSE_PROFILES", "") and m["model_type"] == LLMType.EMBEDDING and m["fid"] == "Builtin" and m["llm_name"] == os.getenv("TEI_MODEL", ""):
                m["available"] = True

        llm_set = set([m["llm_name"] + "@" + m["fid"] for m in llms])
        for o in objs:
            if o.llm_name + "@" + o.llm_factory in llm_set:
                continue
            llms.append({"llm_name": o.llm_name, "model_type": o.model_type, "fid": o.llm_factory, "available": True, "status": StatusEnum.VALID.value})

        res = {}
        for m in llms:
            if model_type and m["model_type"].find(model_type) < 0:
                continue
            if m["fid"] not in res:
                res[m["fid"]] = []
            res[m["fid"]].append(m)

        return get_json_result(data=res)
    except Exception as e:
        return server_error_response(e)


@manager.route("/tongyi_models", methods=["POST"])  # noqa: F821
@login_required
@validate_request("api_key")
async def tongyi_models():
    """
    获取阿里云百炼（Tongyi-Qianwen）的所有可用模型列表

    此 API 通过调用阿里云百炼的 /v1/models 接口动态获取模型列表，
    解决静态配置模型列表无法获取所有可用模型的问题。

    请求参数:
        api_key: 阿里云百炼 API Key (必填)
        base_url: API base URL (可选，默认为阿里云百炼 OpenAI 兼容接口地址)

    返回:
        models: 模型列表，包含模型名称、类型等信息
    """
    try:
        req = await get_request_json()
        api_key = req["api_key"]
        base_url = req.get("base_url", TONGYI_DEFAULT_BASE_URL)

        # 获取模型列表
        models = await fetch_tongyi_models(api_key, base_url)

        if not models:
            return get_data_error_result(
                message="无法获取模型列表，请检查 API Key 是否正确或网络是否正常"
            )

        # 整理返回数据
        result_models = []
        for model in models:
            result_models.append({
                "llm_name": model["id"],
                "model_type": model["type"],
                "available": True,
                "fid": "Tongyi-Qianwen"
            })

        return get_json_result(data={"models": result_models, "total": len(result_models)})

    except Exception as e:
        logging.exception(f"Error in tongyi_models API: {e}")
        return server_error_response(e)


@manager.route("/tongyi_sync_models", methods=["POST"])  # noqa: F821
@login_required
@validate_request("api_key")
async def tongyi_sync_models():
    """
    同步阿里云百炼模型到用户配置

    此 API 用于在配置 Tongyi-Qianwen API Key 后，
    自动获取所有可用模型并保存到用户的 TenantLLM 配置中。

    请求参数:
        api_key: 阿里云百炼 API Key (必填)
        base_url: API base URL (可选)

    返回:
        success: 是否成功
        sync_count: 同步的模型数量
    """
    try:
        req = await get_request_json()
        api_key = req["api_key"]
        base_url = req.get("base_url", TONGYI_DEFAULT_BASE_URL)
        tenant_id = current_user.id

        # 获取模型列表
        models = await fetch_tongyi_models(api_key, base_url)

        if not models:
            return get_data_error_result(
                message="无法获取模型列表，请检查 API Key 是否正确或网络是否正常"
            )

        sync_count = 0
        for model in models:
            llm_name = model["id"]
            model_type = model["type"]

            # 获取默认 max_tokens
            max_tokens = get_default_max_tokens(llm_name)

            llm_config = {
                "api_key": api_key,
                "api_base": base_url,
                "max_tokens": max_tokens,
            }

            # 检查是否已存在，如果存在则更新，不存在则新增
            if not TenantLLMService.filter_update(
                [
                    TenantLLM.tenant_id == tenant_id,
                    TenantLLM.llm_factory == "Tongyi-Qianwen",
                    TenantLLM.llm_name == llm_name
                ],
                llm_config
            ):
                TenantLLMService.save(
                    tenant_id=tenant_id,
                    llm_factory="Tongyi-Qianwen",
                    llm_name=llm_name,
                    model_type=model_type,
                    api_key=api_key,
                    api_base=base_url,
                    max_tokens=max_tokens,
                )
            sync_count += 1

        logging.info(f"Synced {sync_count} Tongyi-Qianwen models for tenant {tenant_id}")
        return get_json_result(data={"success": True, "sync_count": sync_count})

    except Exception as e:
        logging.exception(f"Error in tongyi_sync_models API: {e}")
        return server_error_response(e)


def get_default_max_tokens(model_name: str) -> int:
    """
    根据模型名称获取默认的 max_tokens 值

    Args:
        model_name: 模型名称

    Returns:
        int: 默认 max_tokens 值
    """
    # 长文本模型
    if "long" in model_name.lower():
        return 1000000

    # 大型模型（1M context）
    if any(kw in model_name.lower() for kw in ["turbo", "flash", "1m", "1M"]):
        return 1000000

    # 中型模型（128k - 256k）
    if any(kw in model_name.lower() for kw in ["plus", "max", "128k", "256k", "132k"]):
        return 131072

    # VL 模型
    if any(kw in model_name.lower() for kw in ["vl", "vision"]):
        return 765

    # Embedding 模型
    if "embedding" in model_name.lower():
        return 8192

    # Speech2Text 模型
    if any(kw in model_name.lower() for kw in ["asr", "speech"]):
        return 8000

    # TTS 模型
    if any(kw in model_name.lower() for kw in ["tts", "sambert"]):
        return 2048

    # Rerank 模型
    if "rerank" in model_name.lower():
        return 4000

    # 默认值
    return 8192
