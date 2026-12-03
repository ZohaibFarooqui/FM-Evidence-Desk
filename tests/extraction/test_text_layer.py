from decimal import Decimal

import pytest

from fmdesk.extraction.accuracy import score_case
from fmdesk.extraction.assemble import extract_folder
from fmdesk.extraction.text_layer import TextLayerProvider
from fmdesk.extraction.types import ExtractionError
from fmdesk.synth import SCENARIOS


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_text_layer_matches_truth_on_every_scenario(rendered, scenario):
    folder, bundle = rendered[scenario]
    res = extract_folder(folder, TextLayerProvider(), context=None)
    assert res.errors == []
    score = score_case(res.case, bundle.case)
    assert score.total > 0
    assert score.accuracy == 1.0, score.wrong[:5]


def test_text_layer_provenance_has_page_and_bounding_area(rendered):
    folder, _ = rendered["good_a"]
    res = extract_folder(folder, TextLayerProvider())
    net = [f for f in res.fields if f.provenance.location == "net_pay"]
    assert len(net) == 6
    for f in net:
        x0, top, x1, bottom = f.provenance.bbox
        assert 0 <= x0 < x1 and 0 <= top < bottom <= 842
        assert f.provider == "text_layer"
    txn = [f for f in res.fields if f.provenance.location.startswith("line ")]
    assert txn and all(f.provenance.bbox for f in txn)


def test_multipage_statement_keeps_page_numbers(rendered):
    folder, bundle = rendered["good_a"]
    res = extract_folder(folder, TextLayerProvider())
    for s in res.case.statements:
        assert [t.page for t in s.transactions] == [t.page for t in
               next(x for x in bundle.case.statements if x.doc_id == s.doc_id).transactions]


def test_no_text_layer_is_reported(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    p = tmp_path / "synth_blank.pdf"
    c = Canvas(str(p))
    c.rect(10, 10, 50, 50)
    c.save()
    with pytest.raises(ExtractionError) as e:
        TextLayerProvider().extract(p)
    assert "text layer" in str(e.value)


def test_unrecognised_document_is_a_clean_error(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    p = tmp_path / "synth_other.pdf"
    c = Canvas(str(p))
    c.drawString(50, 700, "Shopping list: eggs, milk and some more text to pass the minimum")
    c.save()
    with pytest.raises(ExtractionError):
        TextLayerProvider().extract(p)


def test_money_is_decimal(rendered):
    folder, _ = rendered["good_a"]
    res = extract_folder(folder, TextLayerProvider())
    assert all(isinstance(p.net_pay, Decimal) for p in res.case.payslips)
