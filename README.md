# Multi-Step Content Agent (stress-tested)

A planner → researcher → writer → reviewer agent team that produces a weekly content pack (blog draft, 3 social posts, newsletter), logs every tool call, and catches claims without a source. This version has been **stress-tested and hardened**: see `STRESS_TEST_REPORT.md`.

```
Planner -> Researcher -> Writer -> Reviewer -> (Writer revises) -> Reviewer ... -> final pack
```

## Stress test results
| | Passed |
|---|---|
| Original agent | 6 / 22 |
| Hardened agent | 22 / 22 |

14 problems found and fixed, including crashes, a prompt injection reaching the model, a bypassable cost cap, and a reviewer that could approve an unchecked pack. Full write-up with fixes and before/after tests: **`STRESS_TEST_REPORT.md`**.

## Run
```bash
pip install -r requirements.txt
cp .env.example .env                      # add your GEMINI_API_KEY
python main.py --brand "Notion" --audience "students" --tone "friendly, practical"
```
Output goes to `output/<brand>-<year>-W<week>/`: `content_pack.md`, `tool_calls.jsonl`, `tool_log.md`, `reviewer_report.md`, `fact_sheet.md`, `run_summary.json`.

## Test
```bash
python stress_tests.py                    # 22 offline stress tests, no API key
python demo.py                            # offline demo of the pipeline (scripted model)
python live_stress.py                     # real Gemini model with tricky inputs (costs a little)
```

## Safety features
- Input check before any model call (empty, instruction-like or oversized inputs are rejected)
- Planner can refuse off-topic requests
- Web content is labelled untrusted, injection-like lines are removed, results are length-capped
- Fact sheet lines without a valid source are downgraded to UNVERIFIED
- Step limit, allowed-tool list and a cost cap that also checks input size before each call
- Model errors end the run cleanly with logs saved
- Honest status: `approved`, `approved_scan_only`, `needs_human_review`, `refused_off_topic`, `rejected_input`, `no_sources`, `stopped_by_guardrail`, `error`

## Files
`main.py`, `pipeline.py`, `roles.py`, `reviewer.py`, `safety.py`, `agent.py`, `guardrails.py`, `research.py`, `llm_gemini.py`, `toollog.py`, `demo.py`, `stress_tests.py`, `live_stress.py`, `STRESS_TEST_REPORT.md`, `results/`.

## Limits
A claim that is *sourced* but comes from a misleading page can still pass the reviewer. Always read the pack before publishing. See section 6 of the report.
