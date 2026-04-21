import sys
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest


def load_rerank_model():
    module_path = Path(__file__).resolve().parents[3] / "rag" / "llm" / "rerank_model.py"
    spec = importlib.util.spec_from_file_location("rerank_model_under_test", module_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class DashscopeLikeResponse(dict):
    def __getattr__(self, attr):
        return self[attr]


def test_qwen_rerank_error_without_text_field(monkeypatch):
    response = DashscopeLikeResponse(
        status_code=400,
        code="AccessDenied",
        message="Access denied",
        request_id="req-1",
    )

    class FakeTextReRank:
        class Models:
            gte_rerank = "gte-rerank"

        @staticmethod
        def call(**kwargs):
            return response

    monkeypatch.setitem(sys.modules, "dashscope", SimpleNamespace(TextReRank=FakeTextReRank))

    rerank_model = load_rerank_model()
    reranker = rerank_model.QWenRerank("test-key")
    with pytest.raises(ValueError) as exc_info:
        reranker.similarity("query", ["doc"])

    message = str(exc_info.value)
    assert "Error calling QWenRerank model gte-rerank: 400" in message
    assert "Access denied" in message
    assert "KeyError" not in message
