from datetime import date

from fmdesk.models import Case
from fmdesk.rules.engine import build_context
from fmdesk.synth import generate_case


def case_of(name: str = "good_a", seed: int = 1) -> Case:
    return generate_case(name, seed).case


def run(module, case: Case, results=None):
    ctx = build_context(case)
    if results:
        ctx.results.update(results)
    return module.check(case, ctx)


def with_app_date(case: Case, d: date) -> Case:
    return case.model_copy(update={"application_date": d}, deep=True)
