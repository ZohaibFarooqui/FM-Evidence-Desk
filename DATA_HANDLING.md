# Data handling (read before touching any file)

**Synthetic data only.** Every person, employer, account number and document in this
repository and in every test, prompt and demo is invented. Generated files carry a
"SYNTHETIC SAMPLE" footer, use sort codes in the unallocated `00-00-` range, and live
under `data/synthetic/` (git-ignored).

**No real client documents** (payslip, bank statement, passport, P60, letter) may enter
this repository, a developer machine, a test fixture, a prompt or an LLM call until ALL of
the following exist in writing and are recorded in `docs/gates.md`:

1. a completed DPIA;
2. a signed data processing agreement with the data controller (the firm);
3. the solicitor's opinion on the s.82/s.84 line and on privilege;
4. verified in-region (UK) inference for any model that would see the documents.

This includes "just one redacted example from a friend". If something looks real, stop
and tell the founder. Never log extracted values, names or account numbers.
