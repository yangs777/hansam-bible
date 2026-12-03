# Church PC scheduled task (paste into Claude desktop → Code → Scheduled)

- Name: `원문성경 교회 워커`
- Folder: the clone, e.g. `C:\hansam-bible` (branch `church-worker`)
- Schedule: every day at 01:07, 05:07, 09:07, 13:07, 17:07, 21:07
- Model: the strongest model the church account offers (Opus if available), effort high
- Permission mode: the one that lets it run git and python without asking (the run is unattended)

Prompt to paste (English on purpose — it is read by Claude, not people):

```
Hansam Bible church worker run (owner-authorized 2026-12-03).
Work only in this folder (repo yangs777/hansam-bible, branch church-worker).
1. If %USERPROFILE%\.hansam-church-worker.lock exists and is younger than 3 hours, another run is live: stop now, change nothing.
2. Otherwise read automation/church-worker/WORKER.md and follow it exactly, starting at step 1 (lock), unit after unit, until quota >= 90%, context ~60% (write handoff), or the queue is blocked.
3. Never push main, deploy, publish, delete others' files, spend money or change account settings.
4. Always remove the lock file when you finish, also after an error.
End with one Korean line: units done this run, next unit, quota.
```
