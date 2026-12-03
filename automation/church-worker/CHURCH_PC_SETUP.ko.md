# 교회 PC 원문성경 워커 설치 (주인님용, 약 20분)

교회 컴퓨터의 Claude(다른 계정)가 남는 주간 한도로 원문성경 다음 대목의 준비 자료를 만들어 GitHub에 올리게 하는 설정입니다. 집 PC의 번역 파이프라인이 그 자료를 받아 씁니다. 교회 쪽은 번역 준비만 하고, 사이트 공개·삭제·결제는 하지 않습니다.

## 설치 때 알려 주실 것 (오케스트레이터에게)
- 교회 PC Claude 계정의 주간 사용량: ____ %, 리셋: ____요일 ____시
- 고를 수 있는 가장 좋은 모델: (Opus 가능 / Sonnet까지)
- 교회 PC가 켜져 있는 시간: (24시간 / ____시~____시) → 24시간이 아니면 예약 시간을 그 안으로 줄입니다.

## 1. 프로그램 (교회 PC)
- [ ] Claude 데스크톱 앱 설치 → 교회에 맡긴 주인님 명의 구글 계정으로 로그인.
- [ ] Git 설치(https://git-scm.com, 기본값으로 다음만 누르기).
- [ ] Python 3.10 이상 설치("Add python.exe to PATH" 체크).

## 2. GitHub 권한 (교회 GitHub 계정을 협업자로, main은 보호)
교회 홈페이지를 관리하는 교회 GitHub 계정을 씁니다. 그 계정은 원문성경 저장소에 쓰기 권한만 받고, main(사이트 공개 브랜치)은 규칙으로 막습니다. 나중에 후임자에게 계정을 넘겨도 원문성경 사이트는 안전합니다.
- [ ] (집, yangs777로) github.com/yangs777/hansam-bible → Settings → Collaborators → Add people → 교회 GitHub 계정 → Write.
- [ ] (집, yangs777로) Settings → Rules → Rulesets → New branch ruleset
  - 이름 `protect-main`, Enforcement: Active
  - Target branches: Include default branch(main)
  - Bypass list: Repository admin(= 주인님, 집 PC의 자동 공개는 그대로 됨)
  - 체크: Restrict updates, Restrict deletions, Block force pushes → 저장.
  - (원하시면 이 두 단계는 집 쪽 Claude가 대신 할 수 있습니다. 교회 GitHub 계정 이름만 알려 주세요.)
- [ ] (교회 PC, 교회 GitHub 계정으로) 초대 메일·알림에서 수락.
- [ ] (교회 GitHub 계정) Settings → Developer settings → Fine-grained tokens → Generate new token.
  - Resource owner: 교회 계정, Repository access: `yangs777/hansam-bible`만
  - Permissions → Contents: Read and write (나머지는 없음), 만료 90일
- [ ] 교회 PC에서 PowerShell을 열고 차례로:
```powershell
git clone https://github.com/yangs777/hansam-bible.git C:\hansam-bible
```
```powershell
cd C:\hansam-bible; git checkout church-worker
```
```powershell
git config user.name "Hansam Church Worker"; git config user.email "church-worker@users.noreply.github.com"
```
  - 처음 push할 때 로그인 창이 뜨면 비밀번호 칸에 위 토큰을 붙여 넣습니다(Windows가 기억함).

## 3. 컴퓨터가 잠들지 않게
- [ ] 설정 → 시스템 → 전원 → 화면 끄기는 자유, **절전 모드: 안 함**.
- [ ] Claude 앱은 켜 둔 채로 둡니다(창 최소화는 괜찮음). Windows 업데이트 자동 재시작 시간은 낮 시간 밖으로.

## 4. 예약 작업 붙여 넣기
- [ ] Claude 앱 → Code → 예약 작업(Scheduled) → 새로 만들기.
- [ ] 폴더 `C:\hansam-bible`, 시간 매일 01:07·05:07·09:07·13:07·17:07·21:07.
- [ ] 프롬프트는 저장소의 `automation/church-worker/SCHEDULED_TASK_PROMPT.md` 안의 상자 글을 그대로 복사.
- [ ] 묻지 않고 git·python을 실행할 수 있는 권한 모드로(무인 실행이라 물으면 멈춥니다).
- [ ] "지금 실행"을 한 번 눌러 첫 실행이 GitHub `church-worker` 브랜치에 올라오는지 확인 → 오케스트레이터에게 "설치 끝"이라고 알려 주세요.

## 하지 않아도 되는 것
- 결과 검토는 집 쪽이 주 1회 싸게 훑어봅니다. 교회 쪽에서 따로 볼 것은 없습니다.
- 멈추고 싶으면 예약 작업을 끄기만 하면 됩니다.
