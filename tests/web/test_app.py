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


# ---- UK dates, pre-fill, summary, client request, page viewer -------------------------------
def test_upload_accepts_a_uk_format_application_date(client, tmp_path):
    b = generate_case("good_a")
    write_bundle(b, tmp_path / "src")
    files = [("files", (f.name, f.read_bytes(), "application/pdf")) for f in sorted((tmp_path / "src").glob("synth_*.pdf"))]
    d = b.case.application_date
    data = {"sponsor_name": b.case.sponsor_name, "category": "A", "application_date": f"{d:%d/%m/%Y}"}
    r = client.post("/api/runs/upload", files=files, data=data)
    assert r.status_code == 200, r.text
    assert r.json()["case"]["application_date"] == d.isoformat()
    assert r.json()["case"]["application_date_display"] == f"{d.day} {d:%b %Y}"


def test_upload_rejects_a_bad_date_naming_the_expected_format(client):
    r = client.post("/api/runs/upload", files=[("files", ("synth_x.pdf", b"%PDF-1.4", "application/pdf"))],
                    data={"sponsor_name": "X Y", "category": "A", "application_date": "31/02/2026"})
    assert r.status_code == 422 and "DD/MM/YYYY" in r.json()["detail"]


def test_prefill_from_filenames(client):
    b = generate_case("missing_month")
    names = [f"{b.case.case_id}_payslip_2026-05.pdf", f"{b.case.case_id}_stmt_2026-05.pdf"]
    r = client.post("/api/prefill", json={"filenames": names})
    assert r.status_code == 200
    j = r.json()
    assert j["matched"] and j["scenario"] == "missing_month" and j["sponsor_name"] == b.case.sponsor_name
    assert j["application_date"] == f"{b.case.application_date:%d/%m/%Y}" and j["category"] == "A"
    assert "required months are" in j["period"]["text"]


def test_prefill_from_an_uploaded_truth_file(client):
    b = generate_case("good_b")
    r = client.post("/api/prefill", json={"filenames": ["x.pdf"], "truth": json.loads(b.truth_json())})
    assert r.json()["matched"] and r.json()["category"] == "B"


def test_prefill_unknown_set_is_not_an_error(client):
    r = client.post("/api/prefill", json={"filenames": ["synth_unknown_set.pdf"]})
    assert r.status_code == 200 and r.json()["matched"] is False


def test_period_preview_explains_a_changed_date(client):
    r = client.post("/api/period", json={"scenario": "good_a", "application_date": "01/12/2026", "category": "A"})
    assert r.status_code == 200
    t = r.json()["text"]
    assert "1 Dec 2026" in t and "Jun–Nov 2026" in t and "November is missing" in t
    bad = client.post("/api/period", json={"scenario": "good_a", "application_date": "12/31/2026", "category": "A"})
    assert bad.status_code == 422 and "DD/MM/YYYY" in bad.json()["detail"]


def test_scenario_run_can_use_an_edited_date(client):
    r = client.post("/api/runs", json={"scenario": "good_a", "application_date": "01/12/2026"})
    run = r.json()
    assert run["case"]["application_date"] == "2026-12-01"
    assert run["summary"]["counts"]["defect"] > 0 and "November" in run["period"]["text"]


def test_good_scenarios_run_all_clear_by_default(client):
    run = make_run(client, "good_a")
    s = run["summary"]
    assert s["counts"]["defect"] == 0 and s["counts"]["cannot_tell"] == 0 and s["counts"]["pass"] >= 5
    assert s["tone"] == "ok" and "No issues" in s["headline"]
    assert s["counted_figure"] == "36000.00" and s["threshold"] and s["required_period"]


def test_summary_counts_issues_for_a_bad_case(client):
    run = make_run(client, "missing_month")
    s = run["summary"]
    assert s["tone"] == "review" and s["headline"].endswith("to review") and s["counts"]["defect"] >= 1
    assert s["counted_figure"] is None
    assert "July" in run["period"]["text"]


def test_client_request_is_in_the_run(client):
    run = make_run(client, "missing_month")
    assert "your payslip for July 2026" in run["client_request"]
    assert make_run(client, "good_a")["client_request"] == ""


def test_documents_carry_a_group_and_key_flags(client):
    run = make_run(client, "good_a")
    roles = {d["role"] for d in run["documents"]}
    assert {"Employer letter", "Payslip", "Bank statement"} <= roles
    keyed = {(f["name"]) for f in run["fields"] if f["key"]}
    assert {"net_pay", "gross_pay", "gross_annual_salary"} <= keyed
    assert not any(f["key"] for f in run["fields"] if f["name"].startswith("line "))
    assert all(f["group"] in ("Employer letter", "Payslips", "Bank statements") for f in run["fields"])


def test_page_image_with_highlight(client):
    run = make_run(client, "good_a")
    f = next(x for x in run["fields"] if x["name"] == "net_pay")
    box = ",".join(str(v) for v in f["bbox"])
    r = client.get(f"{f['source_url']}/page/{f['page']}.png", params={"box": box})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content[:4] == b"\x89PNG"
    plain = client.get(f"{f['source_url']}/page/1.png")
    assert plain.content != r.content  # the highlighted box changes the image
    assert client.get(f"{f['source_url']}/page/99.png").status_code == 404
    assert client.get(f"{f['source_url']}/page/1.png", params={"box": "a,b"}).status_code == 422


def test_home_page_is_server_rendered_with_uk_date_input(client):
    html = client.get("/").text
    assert "DD/MM/YYYY" in html and 'type="date"' not in html
    assert g.scan_text_for_banned(html) == []


def test_scenarios_carry_prefill_details(client):
    sc = {s["name"]: s for s in client.get("/api/scenarios").json()}
    b = generate_case("good_b")
    p = sc["good_b"]["prefill"]
    assert p["sponsor_name"] == b.case.sponsor_name and p["category"] == "B"
    assert p["application_date"] == f"{b.case.application_date:%d/%m/%Y}"
    assert "period" in sc["good_b"] and sc["good_b"]["period"]["ok"] is True


def test_gap_list_has_no_raw_threshold_metadata(client):
    run = make_run(client, "below_threshold")
    texts = [g["text"] for g in run["gaps"]]
    assert not any(t.startswith(("threshold source:", "note:")) for t in texts)
    assert any("below the configured threshold" in t for t in texts)
