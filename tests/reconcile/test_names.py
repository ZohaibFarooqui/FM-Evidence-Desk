import pytest

from fmdesk.reconcile.names import name_similarity, normalise_payer, person_matches


@pytest.mark.parametrize("raw,expected", [
    ("BGC EXAMPLIA LOGISTICS LTD SALARY", "EXAMPLIA LOGISTICS"),
    ("Examplia Logistics Limited", "EXAMPLIA LOGISTICS"),
    ("FPI Testbury Foods Ltd.", "TESTBURY FOODS"),
    ("  notreal   engineering  plc ", "NOTREAL ENGINEERING"),
])
def test_normalise_payer(raw, expected):
    assert normalise_payer(raw) == expected


def test_identical_after_normalisation_scores_one():
    assert name_similarity("BGC EXAMPLIA LOGISTICS LTD SALARY", "Examplia Logistics Ltd") == 1.0


def test_truncated_payer_scores_high():
    assert name_similarity("BGC EXAMPLIA LOG", "Examplia Logistics Ltd") >= 0.9


def test_very_short_prefix_is_not_a_truncation_match():
    assert name_similarity("BGC EXA", "Examplia Logistics Ltd") < 0.8


def test_different_employer_scores_low():
    assert name_similarity("BGC TESTBURY FOODS", "Examplia Logistics Ltd") < 0.5


@pytest.mark.parametrize("a,b,ok", [
    ("Alex Testerson", "ALEX TESTERSON", True),
    ("Alex Testerson", "Mr A Testerson", True),
    ("Alex Testerson", "Testerson, Alex", True),
    ("Alex Testerson", "Brooke Samplestone", False),
    ("Alex Testerson", "Blake Testerson", False),
])
def test_person_matches(a, b, ok):
    assert person_matches(a, b) is ok
