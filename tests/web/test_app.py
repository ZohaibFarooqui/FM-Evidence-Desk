import json

import pytest
from fastapi.testclient import TestClient

from fmdesk.synth import generate_case
from fmdesk.synth.render import write_bundle
from fmdesk.web.app import create_app
from tests import guardrails as g


@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(tmp_path / "demo"))


def make_run(client, scenario="good_a", provider="auto"):
    r = client.post("/api/runs", json={"scenario": scenario, "provider": provider})
    assert r.status_code == 200, r.text
    return r.json()


def test_home_page_has_the_demo_banner(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Demo — synthetic data only" in r.text
    assert g.scan_text_for_banned(r.text) == []


def test_lists_scenarios_and_providers(client):
    sc = client.get("/api/scenarios").json()
    assert any(s["name"] == "missing_month" and s["description"] for s in sc)
    names = {p["name"] for p in client.get("/api/providers").json()}
    assert {"auto", "fake", "text", "ocr"} <= names
    assert "anthropic" not in names and "gemini" not in names  # hosted providers are not offered


def test_scenario_run_returns_facts_rules_gaps(client):
    run = make_run(client, "missing_month")
    assert run["banner"].startswith("Demo")
    f = next(x for x in run["fields"] if x["name"] == "net_pay")
    assert f["page"] == 1 and f["source_url"].startswith(f"/api/runs/{run['id']}/documents/")
    assert any(r["rule_id"] == "FMSE-2A" and r["status"] == "defect" and "2(a)" in r["citation"] for r in run["rules"])
    assert any(gp["kind"] == "missing" for gp in run["gaps"])
    assert run["notice"]


def test_good_case_has_no_gaps_and_works_with_fake_provider(client):
    assert make_run(client, "good_a")["gaps"] == []
    assert make_run(client, "good_a", "fake")["provider"] == "fake"


def test_source_document_and_downloads(client):
    run = make_run(client, "good_a")
    rid = run["id"]
    src = client.get(run["fields"][0]["source_url"])
    assert src.status_code == 200 and src.content.startswith(b"%PDF")
    b = client.get(f"/api/runs/{rid}/bundle.pdf")
    assert b.status_code == 200 and b.content.startswith(b"%PDF") and "attachment" in b.headers["content-disposition"]
    n = client.get(f"/api/runs/{rid}/file-note.md")
    assert n.status_code == 200 and "not advice" in n.text.lower()
    assert client.get(f"/api/runs/{rid}/file-note.pdf").content.startswith(b"%PDF")


def test_unknown_run_and_traversal_are_404(client):
    assert client.get("/api/runs/nope").status_code == 404
    run = make_run(client)
    assert client.get(f"/api/runs/{run['id']}/documents/..%2F..%2Fsecret").status_code == 404


def test_signoff_records_initials_and_time_without_content(client, tmp_path):
    run = make_run(client, "good_a")
    r = client.post(f"/api/runs/{run['id']}/signoff", json={"initials": "ab"})
    assert r.status_code == 200
    entry = r.json()
    assert entry["initials"] == "AB" and entry["at"].endswith("Z")
    lines = (tmp_path / "demo" / "audit_log.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[-1])
    assert rec["initials"] == "AB" and rec["run_id"] == run["id"] and rec["ruleset_version"]
    assert "Testerson" not in lines[-1] and "net_pay" not in lines[-1]  # no names or values in the log
    assert client.get(f"/api/runs/{run['id']}").json()["signoffs"][0]["initials"] == "AB"


def test_signoff_needs_a_waiver_when_a_rule_cannot_tell(client):
    run = make_run(client, "missing_month")
    assert any(r["status"] == "cannot_tell" for r in run["rules"])
    url = f"/api/runs/{run['id']}/signoff"
    assert client.post(url, json={"initials": "AB"}).status_code == 400
    ok = client.post(url, json={"initials": "AB", "waiver_reason": "adviser will request the payslip"})
    assert ok.status_code == 200 and ok.json()["waiver_reason"]


@pytest.mark.parametrize("bad", ["", "A", "ABCDE", "A1", "<b>"])
def test_signoff_rejects_bad_initials(client, bad):
    run = make_run(client)
    assert client.post(f"/api/runs/{run['id']}/signoff", json={"initials": bad}).status_code == 422


def test_upload_synthetic_pdf_set(client, tmp_path):
    b = generate_case("amount_mismatch")
    write_bundle(b, tmp_path / "src")
    files = [("files", (f.name, f.read_bytes(), "application/pdf")) for f in sorted((tmp_path / "src").glob("synth_*.pdf"))]
    data = {"sponsor_name": b.case.sponsor_name, "category": "A",
            "application_date": b.case.application_date.isoformat(), "provider": "auto"}
    r = client.post("/api/runs/upload", files=files, data=data)
    assert r.status_code == 200, r.text
    run = r.json()
    assert any(gp["kind"] == "inconsistent" for gp in run["gaps"])
    assert len(run["documents"]) == len(files)


def test_upload_rejects_non_synthetic_names(client):
    r = client.post("/api/runs/upload", files=[("files", ("payslip_jan.pdf", b"%PDF-1.4", "application/pdf"))],
                    data={"sponsor_name": "X Y", "category": "A", "application_date": "2026-11-12"})
    assert r.status_code == 400 and "synth_" in r.json()["detail"]


def test_upload_unreadable_file_is_a_clean_error(client):
    r = client.post("/api/runs/upload", files=[("files", ("synth_junk.pdf", b"not a pdf", "application/pdf"))],
                    data={"sponsor_name": "X Y", "category": "A", "application_date": "2026-11-12"})
    assert r.status_code == 422 and "detail" in r.json()
