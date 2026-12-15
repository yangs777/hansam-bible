# 가람 PC 설정 (가람 PC의 Claude가 하는 일)

1. GitHub 권한 확인: `gh auth status`가 garam-wispro로 로그인돼 있는지 확인합니다. 주인님이 yangs777/hansam-bible
   협업자 초대를 수락해야 push가 됩니다. 초대 수락은 https://github.com/yangs777/hansam-bible/invitations 에서 합니다.
2. 저장소 받기(영상 작업 폴더와 따로): `git clone https://github.com/yangs777/hansam-bible.git %USERPROFILE%\hansam-bible-garam`
   → `git checkout garam-worker` → `git config user.name "Hansam Garam Worker"`.
3. 시험 1회: Codex를 그 폴더에서 열고 `AUTOMATION_PROMPT.md` 내용을 한 번 그대로 실행합니다.
   `python tools/garam_check.py <unit>`가 PASS이고 garam-worker 브랜치에 보고 파일이 올라가면 성공입니다.
4. 예약: Codex 자동화(3시간마다)에 `AUTOMATION_PROMPT.md` 내용을 넣습니다. Codex 앱 자동화가 없으면 Windows 작업
   스케줄러로 `codex exec --cd %USERPROFILE%\hansam-bible-garam "<AUTOMATION_PROMPT 내용>"`을 3시간마다 실행합니다.
   권한 방식(승인 모드)은 주인님 설정을 따르고 바꾸지 않습니다.
5. 사용량 규칙(주인님 12-16 "가람 코덱스를 사용할때 리셋 날짜를 염두 하는게 좋겠다. 금 토 일 혹은 월 아침에 리셋이면 맘대로 써도 되는데 그게 아니면 조심해야해서 그래"):
   매 회차 `python tools/garam_gate.py`가 이 PC Codex의 주간 리셋 시각을 읽습니다. 리셋이 금요일~월요일 낮 12시(한국 시간) 사이이고 지금이 그 금요일 이후면 주간 5%만 남기고 씁니다. 그 밖에는 가람 몫으로 주간 40% 이상을 남기고 하루에 조금씩만 씁니다. 다 못 끝낼 단위는 시작하지 않습니다.
6. 하지 않는 일: main에 push, 배포, PR 병합, 결제·충전, 계정 설정 변경, 다른 폴더·영상 작업 건드리기.
