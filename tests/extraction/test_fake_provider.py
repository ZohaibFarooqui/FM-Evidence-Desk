import pytest

from fmdesk.extraction.assemble import extract_folder
from fmdesk.extraction.fake import FakeProvider
from fmdesk.extraction.types import ExtractionError
from fmdesk.synth import SCENARIOS


@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_fake_provider_replays_truth_exactly(rendered, scenario):
    folder, bundle = rendered[scenario]
    res = extract_folder(folder, FakeProvider())
    assert res.errors == []
    assert res.case.model_dump(mode="json") == bundle.case.model_dump(mode="json")


def test_every_field_has_provenance(rendered):
    folder, _ = rendered["good_a"]
    res = extract_folder(folder, FakeProvider())
    assert res.fields
    for f in res.fields:
        assert f.provenance.document_id.startswith("synth_") and f.provenance.page >= 1
        assert f.provenance.location and f.provider == "fake"
    locs = {f.provenance.location for f in res.fields}
    assert "net_pay" in locs and any(x.startswith("line ") for x in locs)


def test_fake_provider_without_truth_file_is_a_clean_error(tmp_path):
    pdf = tmp_path / "synth_x.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with pytest.raises(ExtractionError):
        FakeProvider().extract(pdf)
