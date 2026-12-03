# Church PC worker kit (2026-12-03)

Goal: a Claude session on the owner's church PC (different Claude account, leftover weekly quota)
prepares passage dossiers ahead of the home adoption pipeline, costing ~0 tokens on the home side.

Why prep dossiers and not plain drafts: Claude cloud drafts already exist for Gen 2 – Exod 18:5 and
all 53 hard-review units are done. The home bottleneck is the Codex adoption batch, which spends much
of its quota on textual-basis research, footnotes and checks. A dossier per passage (own ko/en/es
proposal + reasons/objections + witnesses actually opened + footnote candidates + two-reviewer
self-check) lets the home batch reuse that evidence after its own independent GPT/Gemini drafts.
Publication rules are unchanged: GPT + Gemini + versioned adoption on the home PC.

| File | Purpose |
|---|---|
| `WORKER.md` | The worker's full rules (one run, step by step) |
| `SCHEDULED_TASK_PROMPT.md` | Text the owner pastes into the church PC's scheduled task (6 runs/day) |
| `CHURCH_PC_SETUP.ko.md` | Owner checklist (Korean) |
| `queue.json` | 22 passage units Gen 12–25 (394 verses); auto-extends chapter by chapter |
| `status.json`, `reports/` | Mailbox read by the home watcher |
| `tools/church_next.py`, `tools/church_check.py`, `tools/test_church_worker.py` | Claim/packet, pre-commit check, tests |

Mailbox: branch `church-worker` of yangs777/hansam-bible. The worker merges `origin/main` in and
pushes only this branch. Pages deploys only from `main`, so nothing here is published.

Home side:
- Watcher (no Claude): `C:\Users\Com\Downloads\_orch_tools\no_claude_jobs\bible_church_poll.py`,
  Windows task `\NoClaude\bible_church_poll` (hourly, created disabled; enable after setup). It posts to
  `orch.py pending` only for BLOCKED reports, no run for 12 h, or a push to main by the worker.
- Pipeline hook (enable when the first dossier lands): add to `automation/LEFTOVER-BATCH-PROMPT.md`
  and Codex automation-2: "After the independent GPT/Gemini initial drafts, `git fetch github
  church-worker` and, if `automation/church-prep/<unit>.json` covers the scope, compare it as an
  existing Claude review record (label it 'Claude, church PC worker'); reuse only witnesses it
  actually opened, with their URLs."
- Weekly spot-check: one cheap reviewer on 3 random verses; no per-run review.
