import json
from types import SimpleNamespace

import pytest

from fmdesk.extraction.accuracy import score_case
from fmdesk.extraction.anthropic_provider import AnthropicProvider
from fmdesk.extraction.assemble import context_from_truth, extract_files
from fmdesk.extraction.gemini_provider import GeminiProvider
from fmdesk.extraction.registry import get_provider
from fmdesk.extraction.types import ExtractionError


def payload_for(model):
    from fmdesk.extraction.fields import doc_type_of
    data = json.loads(model.model_dump_json())
    data.pop("doc_id")
    data.pop("authenticity_evidence", None)
    return {"doc_type": doc_type_of(model), "data": data,
            "regions": [{"field": "net_pay", "page": 1, "bbox": [40, 120, 200, 132], "confidence": 0.9}]}


def truth_models(bundle):
    c = bundle.case
    return {m.doc_id: m for m in [*c.payslips, *c.statements, c.employer_letter]}


def test_hosted_providers_are_off_without_keys():
    with pytest.raises(ExtractionError, match="off"):
        get_provider("anthropic")
    with pytest.raises(ExtractionError, match="off"):
        get_provider("gemini")
    with pytest.raises(ExtractionError, match="off"):
        AnthropicProvider().extract(__import__("pathlib").Path("synth_x.pdf"))


def test_default_provider_names_need_no_paid_service():
    for n in ("auto", "text", "fake"):
        assert get_provider(n)


def test_anthropic_adapter_with_mock_client(rendered, monkeypatch):
    folder, bundle = rendered["good_a"]
    models = truth_models(bundle)
    calls = []

    class FakeMessages:
        def create(self, **kw):
            calls.append(kw)
            # find which file: the document block is base64; map by call order instead
            doc_id = order.pop(0)
            return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=payload_for(models[doc_id]))])

    files = sorted(f for f in folder.glob("synth_*.pdf"))
    order = [f.stem for f in files]
    prov = AnthropicProvider(client=SimpleNamespace(messages=FakeMessages()), model="test-model")
    res = extract_files(files, prov, context_from_truth(folder))
    assert res.errors == []
    assert score_case(res.case, bundle.case).accuracy == 1.0
    assert calls[0]["model"] == "test-model"
    assert calls[0]["tool_choice"]["type"] == "tool" and calls[0]["tools"][0]["input_schema"]
    net = [f for f in res.fields if f.name == "net_pay"][0]
    assert net.provenance.bbox == (40.0, 120.0, 200.0, 132.0) and net.provider == "anthropic"


def test_anthropic_model_is_configurable_by_env(monkeypatch):
    monkeypatch.setenv("FMDESK_ANTHROPIC_MODEL", "some-model")
    assert AnthropicProvider(client=object()).model == "some-model"


def test_gemini_adapter_with_mock_transport(rendered, monkeypatch):
    folder, bundle = rendered["good_a"]
    models = truth_models(bundle)
    files = sorted(folder.glob("synth_*.pdf"))
    order = [f.stem for f in files]
    seen = []

    def post(url, headers, body):
        seen.append((url, headers, body))
        txt = json.dumps(payload_for(models[order.pop(0)]))
        return {"candidates": [{"content": {"parts": [{"text": txt}]}}]}

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-not-a-real-key")
    res = extract_files(files, GeminiProvider(post=post, model="m"), context_from_truth(folder))
    assert res.errors == [] and score_case(res.case, bundle.case).accuracy == 1.0
    assert "m:generateContent" in seen[0][0]
    assert seen[0][2]["generationConfig"]["responseMimeType"] == "application/json"


def test_hosted_providers_refuse_non_synthetic_file_names(tmp_path):
    f = tmp_path / "payslip_jan.pdf"
    f.write_bytes(b"%PDF-1.4")
    prov = GeminiProvider(post=lambda *a: {})
    with pytest.raises(ExtractionError, match="synthetic"):
        prov.extract(f)


def test_bad_model_output_is_a_clean_error(tmp_path):
    f = tmp_path / "synth_a.pdf"
    f.write_bytes(b"%PDF-1.4")
    prov = GeminiProvider(post=lambda *a: {"candidates": [{"content": {"parts": [{"text": "{\"doc_type\": \"payslip\", \"data\": {}}"}]}}]})
    with pytest.raises(ExtractionError, match="schema"):
        prov.extract(f)
