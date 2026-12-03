"""FakeProvider: replays a synthetic scenario's ground-truth file. Default for tests and demos."""
from __future__ import annotations

import json
from pathlib import Path

from fmdesk.extraction.fields import doc_type_of, fields_for
from fmdesk.extraction.types import ExtractedDocument, ExtractionError
from fmdesk.models import Case


def find_truth(folder: Path) -> Path | None:
    found = sorted(folder.glob("synth_*_truth.json"))
    return found[0] if found else None


def load_truth_case(folder: Path) -> Case | None:
    t = find_truth(folder)
    if t is None:
        return None
    return Case.model_validate(json.loads(t.read_text(encoding="utf-8"))["case"])


class FakeProvider:
    name = "fake"

    def extract(self, path: Path) -> ExtractedDocument:
        case = load_truth_case(path.parent)
        if case is None:
            raise ExtractionError("fake provider needs a synth_*_truth.json file beside the document")
        doc_id = path.stem
        candidates = [*case.payslips, *case.statements]
        if case.employer_letter:
            candidates.append(case.employer_letter)
        for m in candidates:
            if m.doc_id == doc_id:
                return ExtractedDocument(doc_id, doc_type_of(m), self.name, m,
                                         fields_for(m, self.name, confidence=1.0))
        raise ExtractionError("document is not listed in the scenario truth file")
