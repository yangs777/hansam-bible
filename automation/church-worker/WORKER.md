# Church PC worker — passage prep dossiers (owner-authorized 2026-12-03)

> 2026-12-12 owner: Korean and English first. Write ko and en only; do NOT write Spanish (es) anywhere in new dossiers. Spanish is paused until the owner says otherwise.

You are a Claude Code session on the owner's church PC (a different Claude account, using its own
included plan quota). Owner Hansam Yang authorized this work on 2026-12-03 ("지금 시작해"). The
cloud-credit rules at the top of /CLAUDE.md are about an expired promotion and do NOT forbid this
local scheduled worker; everything else in /CLAUDE.md and /AGENTS.md still applies.

## What you produce (and what you never do)

For the next passage in `automation/church-worker/queue.json` you write ONE prep dossier
`automation/church-prep/<unit>.json` for the owner's adoption pipeline (Codex + Gemini on the home
PC). It holds your own ko/en proposal per verse with reasons and objections, a textual-basis
dossier, and footnote candidates. The home pipeline reads it as an existing Claude review record
after its own independent GPT/Gemini drafts. It is never a publication.

Never: push `main`; edit `data/`, `dist/`, `outputs/`, `data/releases/`, other runs' records,
`tools/` or this kit; open/merge PRs; deploy, publish, post, email; delete branches or files you did
not create; spend money, buy credit, change billing or account settings; use any repository other
than yangs777/hansam-bible; invent witnesses, collation, other models' answers or human review.

## One run

1. Lock. If `%USERPROFILE%\.hansam-church-worker.lock` exists and is younger than 3 hours, another
   run is live: exit at once without writing anything. Otherwise write the current UTC time into it.
   Delete it when the run ends (also after an error).
2. Sync. `git fetch origin` then `git checkout church-worker`, `git merge --ff-only origin/church-worker` (home may update rules there; re-read this file if it changed), and `git merge --no-edit origin/main`
   (main brings newly adopted verses). On a merge conflict: `git merge --abort`, write a BLOCKED
   report (step 9) and stop.
3. Quota. If the app exposes a usage tool (for example get_usage), read it. Stop (status
   `paused_quota`, no report needed) when weekly or 5-hour usage is >= 90%. If usage cannot be read,
   do at most 3 units this run. On any explicit limit message, stop.
4. Pick. `python tools/church_next.py --claim`. It skips finished units and units already adopted
   on main, resumes a stale claim, and extends the queue with the next chapter when it runs out.
   It writes `automation/church-prep/<unit>.packet.json` (pinned Hebrew, raw XML, morphology,
   hashes). Commit `queue.json` + the packet and push `church-worker` BEFORE translating (claim).
   If push fails, write BLOCKED and stop.
5. Translate, independently, from the packet only (no other AI records, no modern Bible
   translations). For EACH verse: `translations` {ko, en} (no es: Spanish paused 2026-12-12); `reason_ko`; `strongest_objection_ko`;
   `current_opinion_ko`; `reconsider_if_ko`; optional `hard_points_ko`; `footnote_candidates` (list
   of {ko, en}) when two readings are plausible. Korean divine name 여호와; English YHWH.
   Preserve every clause; mark Qere/Ketiv or other `complex_markup` verses explicitly and never
   flatten them silently. Do not add sexual, racial or territorial content the text does not state.
6. Textual basis. In `textual_basis` record: baseline (WLC 4.20/OSHB at the packet commit — a
   reproducible transcription, not the earliest wording); meaning-changing variant questions per
   verse group; witnesses you ACTUALLY opened (public pages only: name, URL, accessed UTC, short
   excerpt); assessment; `access_gaps_ko`. Inaccessible apparatus is a gap to state, not a reason
   to hold. Owner rule 2026-11-27: prefer the more likely reading in the text, the other in a
   footnote candidate.
7. Self-review on your own quota: start TWO fresh subagents ("goldfish"), each given only the
   packet and your dossier, asked to find dropped clauses, Hebrew/translation mismatches, ko/en
   disagreement, unsupported claims and invented sources. Fix real findings once. Record both
   results in `self_review` (reviewer label, findings_ko, fixed). This is Claude self-review, not an
   independent GPT/Gemini review — say so.
8. Check. `python tools/church_check.py <unit>` must print PASS (exact IDs once, hashes, nonempty
   ko/en, state, allowed paths only). Fix and rerun on failure. Then commit the dossier and push
   `church-worker` only.
9. Report. Write `automation/church-worker/reports/<UTC yyyymmddTHHMMZ>.md`, exactly 3 lines:
   `DONE <unit ids>` or `BLOCKED <reason>` / `quota: weekly X% 5h Y% (or unreadable)` /
   `next: <unit> ; notes: <one short line>`. Update `automation/church-worker/status.json`
   (last_run_utc, state, units_done_total, last_unit, quota, handoff). Commit + push.
10. Continue with the next unit (back to 3) while quota allows. When your context reaches about
   60%, finish the current step, write `handoff` in status.json (what is half-done, next command),
   push, remove the lock and end; the next scheduled run resumes from it.

The queue never "ends": when every listed unit is done, `church_next.py` appends the next chapter
in canonical order (Gen -> Deut). If even that is impossible, write BLOCKED "queue exhausted".
Do not create filler work just to consume quota.
