원문성경의 하루 할당량 안에서 진행하는 한 묶음입니다. 주간 리셋 직전까지 기다리지 않습니다.

게이트 판정(실측):
{DECISION}

할 일:
1. 이 저장소의 AGENTS.md, COST-AND-AUTOMATION.ko.md, private/automation-progress.json을 읽는다.
2. 범위는 `python tools/next_scope.py --count <batch_verses>`로 정한다(보류 절은 건너뜀). 위 batch_verses 수만큼만 처리한다. 최대 5절이며 하루 예산이 작으면 1절부터 처리한다. 먼저 진행 기록, 공개 판본, 기존 초안·검토 결과로 중복을 확인한다.
3. Gemini는 `python tools/agy_review.py --prompt-file ... --out private/...`로 부른다(일시 오류 자동 재시도). 독립 GPT·Gemini 제안, 필요한 난구 검토, 실제 모델 최종 의견·반론, 판본 선택 근거와 접근 공백을 보존한다. 로컬 채택도 tools/adopt.py, 빌드·검사, 이전판 보존을 모두 통과해야 한다. 검수 미완료 초안을 채택본으로 보고하지 않는다. 두 읽기가 경쟁하거나 비평장치를 열람할 수 없어도 보류하지 않는다. 더 유력한 읽기를 본문에 채택하고 덜 유력한 읽기는 사유와 함께 그 절의 각주(`footnotes`)로 단다. 보류는 방어 가능한 저본이 전혀 없을 때만 한다(2026-11-27 소유자 지시, AGENTS.md).
4. 완료 상태와 실제 처리 범위를 private/에 보존하고 실제 사용량을 다시 확인한다.

2026-12-23 이전 판본 보관(소유자 결정): 사이트 1GB 한도 중단은 해결됐다. tools/adopt.py가 직전 판본을 GitHub Release `edition-archive`에 올리고 다시 내려받아 대조한다. '보관소를 갱신하지 못했다'(Edition archive not updated)가 나오면 build 전에 `python tools/edition_archive.py`를 실행한다. 다시 실패하면 이유를 기록하고 build·verify·push까지 그대로 진행한다. 그 판본은 사이트에 전체 파일로 남아 있고 다음 채택 때 다시 시도한다. 커밋에 `data/edition-archive.json`, `data/edition-history.json`, `data/releases/`에 새로 생긴 직전 판본 파일을 포함한다(v0.4.74부터는 바뀐 절만 담은 작은 파일이 정상이다). 앞의 두 JSON은 채택할 때마다 바뀌는 것이 정상이니 보존 검사에서 허용한다. 예전 커밋 스크립트의 파일 목록을 그대로 쓰면 이 파일들이 조용히 빠진다. 커밋 뒤 `git status`에 이번 묶음의 파일이 하나도 남지 않았는지 확인한다. `dist/data/releases/`의 오래된 판본이 전체 파일에서 "moved" 안내 JSON으로 바뀌는 것은 정상이며, 불변 검사는 `data/releases/`로 한다. 크기 확인은 verify.py가 한다(9억 바이트).

하지 않는 일:
- 결제, 두 번째 묶음, 리셋권 사용, 설정 변경, 공지 감시. 공개는 채택·build·verify PASS·test_*.py 통과 때만 main 커밋 후 `git push github main`(private/·outputs/ 제외, 2026-11-23 소유자 지시).
- 이미 예약된 예산을 다시 예약하거나 실패한 작업의 예산을 되돌리지 않는다. 두 진입점은 reset_planner.py의 동일한 보호선과 하루 장부를 사용한다.
- 2026-11-05 16:00 KST 이후 새 Claude 클라우드 세션을 만들지 않는다.

끝나면 한국어 5줄 이내로 처리 범위, 검수·채택 상태, 다음 확인 시각을 남긴다. 보호선 접근·한도·보안 검증에 막히면 실제 이유를 기록하고 멈춘다. 게이트가 `final_window=true`로 go를 주면 하루 고정 할당량·이전 예약을 이유로 멈추지 않는다(2026-11-24 소유자 지시).
