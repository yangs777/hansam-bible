# Garam PC worker kit (2026-12-16)

Goal: the Garam PC's own Codex (separate ChatGPT account) writes the expensive part of each adoption
batch — an independent GPT initial draft (ko/en) plus a textual-basis dossier with witnesses actually
opened — ahead of the home pipeline. The home Codex then spends its limited weekly quota only on the
Gemini draft, cross-review, adoption, build and checks.

Publication rules are unchanged: GPT + Gemini drafts, cross-review, versioned adoption, build/verify/tests
on the home PC, Pages only from `main`. This branch is a mailbox and is never deployed.

| File | Purpose |
|---|---|
| `WORKER.md` | The worker's rules (one run = one unit) |
| `AUTOMATION_PROMPT.md` | Text for the Garam PC Codex automation (every 3 h) |
| `SETUP.ko.md` | Setup checklist for the Garam PC Claude (Korean) |
| `queue.json` | Units from Gen 18 on; auto-extends chapter by chapter |
| `status.json`, `reports/` | Mailbox read by the home watcher |
| `tools/garam_next.py`, `tools/garam_check.py`, `tools/test_garam_worker.py` | Claim/packet, pre-commit check, tests |
| `tools/garam_gate.py` | Quota gate: free only when Garam's weekly reset is Fri..Mon 12:00 KST (5% reserve), else keep 40% + daily slice |

Home side:
- Watcher (no Claude): `_orch_tools\no_claude_jobs\bible_church_poll.py --worker garam`, Windows task
  `\NoClaude\bible_garam_poll` (hourly). Wakes the orchestrator only for BLOCKED, 12 h without a run,
  or a worker commit on main.
- Pipeline hook: `automation/LEFTOVER-BATCH-PROMPT.md` step 3-0 (home PC) uses
  `github/garam-worker:automation/garam-prep/<unit>.json` as the independent GPT initial for the verses
  it covers, after checking the Hebrew hashes, and writes `private/batch-<id>-garam-audit.json`.
- Cost: `_orch_tools\no_claude_jobs\bible_batch_cost.py` prints home Codex weekly points per 25 verses,
  with and without a Garam file.
