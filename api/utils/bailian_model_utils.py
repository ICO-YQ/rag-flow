#
#  Copyright 2026 The InfiniFlow Authors. All Rights Reserved.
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

import logging
from urllib.parse import urlparse

from common.constants import LLMType, StatusEnum


TONGYI_QIANWEN_FACTORY = "Tongyi-Qianwen"
DEFAULT_BAILIAN_COMPATIBLE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_DASHSCOPE_API_BASE_URL = "https://dashscope.aliyuncs.com/api/v1"

_COMPATIBLE_MODE_SUFFIX = "/compatible-mode/v1"
_DASHSCOPE_API_SUFFIX = "/api/v1"
_MAX_MODEL_LIST_PAGES = 100
_MODEL_LIST_PAGE_SIZE = 100


def to_dashscope_api_base_url(base_url: str | None) -> str:
    """Convert a Bailian OpenAI-compatible base URL to the DashScope API base URL."""
    normalized = (base_url or DEFAULT_BAILIAN_COMPATIBLE_BASE_URL).strip().rstrip("/")
    if not normalized:
        return DEFAULT_DASHSCOPE_API_BASE_URL
    if normalized.endswith(_DASHSCOPE_API_SUFFIX):
        return normalized
    if normalized.endswith(_COMPATIBLE_MODE_SUFFIX):
        return normalized[: -len(_COMPATIBLE_MODE_SUFFIX)] + _DASHSCOPE_API_SUFFIX
    parsed = urlparse(normalized)
    if parsed.netloc.endswith("dashscope.aliyuncs.com") and not parsed.path:
        return normalized + _DASHSCOPE_API_SUFFIX
    return normalized


def _get_nested_value(data: dict, keys: tuple[str, ...]):
    current = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _model_name(model) -> str:
    if isinstance(model, str):
        return model.strip()
    if not isinstance(model, dict):
        return ""

    for key in ("id", "name", "model", "model_name", "modelId", "model_id"):
        value = model.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    owner = model.get("owner")
    name = model.get("name")
    if isinstance(owner, str) and isinstance(name, str) and name.strip():
        return name.strip()
    return ""


def _normalize_model_name(name: str) -> str:
    if name.lower().startswith("kimi-k2"):
        return name.lower()
    return name


def _first_int(model: dict, keys: tuple[str, ...], default: int = 8192) -> int:
    for key in keys:
        value = model.get(key)
        if isinstance(value, int) and value > 0:
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)

    for path in (
        ("limits", "max_tokens"),
        ("limits", "context_length"),
        ("parameters", "max_tokens"),
        ("parameters", "context_length"),
        ("model_config", "max_tokens"),
        ("model_config", "context_length"),
    ):
        value = _get_nested_value(model, path)
        if isinstance(value, int) and value > 0:
            return value
        if isinstance(value, str) and value.isdigit():
            return int(value)

    return default


def _infer_context_tokens(name: str, model: dict | None = None) -> int:
    lower_name = name.lower()
    if model:
        value = _first_int(
            model,
            (
                "max_tokens",
                "max_context_tokens",
                "context_length",
                "input_token_limit",
                "max_input_tokens",
            ),
            default=0,
        )
        if value > 0:
            return value
    if "1m" in lower_name or "long" in lower_name:
        return 1000000
    if "256k" in lower_name:
        return 256000
    if "128k" in lower_name or "131k" in lower_name or "132k" in lower_name:
        return 131072
    if "64k" in lower_name:
        return 65536
    if "32k" in lower_name:
        return 32768
    if "embedding" in lower_name:
        return 8192
    if "rerank" in lower_name:
        return 4000
    return 8192


def _infer_model_type(name: str, model: dict | None = None) -> str:
    lower_name = name.lower()
    raw_text = ""
    if model:
        raw_text = " ".join(str(model.get(key, "")).lower() for key in ("type", "task", "model_type", "category", "description"))

    combined = f"{lower_name} {raw_text}"
    if "embedding" in combined or "embed" in combined:
        return LLMType.EMBEDDING.value
    if "rerank" in combined or "re-rank" in combined or "ranker" in combined:
        return LLMType.RERANK.value
    if "speech2text" in combined or "speech-to-text" in combined or "asr" in combined or lower_name.startswith("paraformer"):
        return LLMType.SPEECH2TEXT.value
    if "text-to-speech" in combined or "tts" in combined or lower_name.startswith("sambert") or lower_name.startswith("cosyvoice"):
        return LLMType.TTS.value
    if "image2text" in combined or "vision" in combined or "multimodal" in combined or "vl" in lower_name or lower_name.startswith("qvq"):
        return LLMType.IMAGE2TEXT.value
    return LLMType.CHAT.value


def _infer_tags(model_type: str, max_tokens: int) -> str:
    if model_type == LLMType.EMBEDDING.value:
        return f"TEXT EMBEDDING,{max_tokens // 1000 if max_tokens >= 1000 else max_tokens}K"
    if model_type == LLMType.RERANK.value:
        return "RE-RANK,4k"
    if model_type == LLMType.SPEECH2TEXT.value:
        return "SPEECH2TEXT"
    if model_type == LLMType.TTS.value:
        return "TTS"
    if model_type == LLMType.IMAGE2TEXT.value:
        return "LLM,CHAT,IMAGE2TEXT"
    return f"LLM,CHAT,{max_tokens // 1000 if max_tokens >= 1000 else max_tokens}K"


def _iter_models_from_response(response) -> list:
    payload = response.get("output") if isinstance(response, dict) else getattr(response, "output", None)
    if payload is None:
        payload = response
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []

    for key in ("models", "data", "results", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value

    # Some DashScope API responses put pagination data under output.data.
    data = payload.get("data")
    if isinstance(data, dict):
        for key in ("models", "results", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    return []


def _has_next_page(response, page: int, page_size: int, current_count: int, total_count: int) -> bool:
    payload = response.get("output") if isinstance(response, dict) else getattr(response, "output", None)
    if not isinstance(payload, dict):
        return current_count == page_size

    for key in ("has_more", "has_next", "hasNext"):
        if isinstance(payload.get(key), bool):
            return payload[key]
    for key in ("next", "next_page", "nextPage"):
        if payload.get(key):
            return True
    for key in ("total", "total_count", "totalCount"):
        value = payload.get(key)
        if isinstance(value, int):
            return total_count < value
        if isinstance(value, str) and value.isdigit():
            return total_count < int(value)
    return current_count == page_size and page < _MAX_MODEL_LIST_PAGES


def _response_message(response) -> str:
    if isinstance(response, dict):
        return response.get("message") or response.get("code") or "Failed to list Bailian models"
    return getattr(response, "message", None) or getattr(response, "code", None) or "Failed to list Bailian models"


def _response_status_code(response) -> int | None:
    status_code = response.get("status_code") if isinstance(response, dict) else getattr(response, "status_code", None)
    if status_code is None:
        return None
    try:
        return int(status_code)
    except (TypeError, ValueError):
        return None


def fetch_bailian_models(api_key: str, base_url: str | None = None) -> list[dict]:
    """Fetch all visible Bailian/DashScope models and convert them into RAGFlow LLM rows."""
    from dashscope import Models

    api_base = to_dashscope_api_base_url(base_url)
    models: list[dict] = []
    seen = set()

    for page in range(1, _MAX_MODEL_LIST_PAGES + 1):
        response = Models.list(page=page, page_size=_MODEL_LIST_PAGE_SIZE, api_key=api_key, base_address=api_base)
        status_code = _response_status_code(response)
        if status_code and status_code >= 400:
            raise RuntimeError(_response_message(response))

        page_models = _iter_models_from_response(response)
        if not page_models:
            break

        for raw_model in page_models:
            name = _normalize_model_name(_model_name(raw_model))
            if not name or name in seen:
                continue
            seen.add(name)
            raw_dict = raw_model if isinstance(raw_model, dict) else {}
            model_type = _infer_model_type(name, raw_dict)
            max_tokens = _infer_context_tokens(name, raw_dict)
            models.append(
                {
                    "llm_name": name,
                    "model_type": model_type,
                    "fid": TONGYI_QIANWEN_FACTORY,
                    "max_tokens": max_tokens,
                    "tags": _infer_tags(model_type, max_tokens),
                    "is_tools": model_type == LLMType.CHAT.value,
                    "status": StatusEnum.VALID.value,
                }
            )

        if not _has_next_page(response, page, _MODEL_LIST_PAGE_SIZE, len(page_models), len(models)):
            break

    logging.info("Fetched %s Bailian models from %s", len(models), api_base)
    return models
