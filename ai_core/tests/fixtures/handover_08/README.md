# Handover 08 offline replays

`p0_cases.json` contains newly authored Vietnamese database text, two synthetic
raw pages, extraction drafts, local claim IDs and model metadata scenarios.
Permission: authored for this repository; reusable for EduMind tests. No private
PDF, raw API response, answer/rationale payload, credential or human gold is used.

These are **constructed replays**, not captured outputs of the missing PDF
`82ac17165b484f7ef8997966560d4f149a4f0af19ec4220dc12917ca78554a5b`.
The test hash identifies joined synthetic raw text, never that PDF. Source spans
are Python character offsets into these pages. `mode` stays `fixture_test` even
when a replay uses a real model's ID to exercise identity validation.

`test_handover_08_p0.py` checks the current producer and the Summary proposal
loaded into an isolated in-memory module from the reviewable unified diff.
No patch is applied to runtime. Same-chapter duplicate IDs remain invalid.
Strict `xfail` cases are unmet acceptance requirements, **not fixes or passes**.
An unexpected pass fails the suite and requires review of the known-gap record.

Fixture critic scores only exercise control flow. They do not measure semantic
quality, extraction recall or production acceptance. No corpus success rate is
reported. See `docs/ai/HANDOVER_08_REVIEW.md` for actual test results.
