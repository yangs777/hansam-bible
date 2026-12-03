# 교회 PC 원문성경 워커 설치 (주인님용, 약 20분)

교회 컴퓨터의 Claude(다른 계정)가 남는 주간 한도로 원문성경 다음 대목의 준비 자료를 만들어 GitHub에 올리게 하는 설정입니다. 집 PC의 번역 파이프라인이 그 자료를 받아 씁니다. 교회 쪽은 번역 준비만 하고, 사이트 공개·삭제·결제는 하지 않습니다.

## 먼저 확인할 것
- [ ] 그 Claude 계정과 교회 PC를 이 일에 써도 되는지(교회 허락).
- [ ] 그 계정의 주간 사용량 %와 리셋 요일·시각 → 오케스트레이터에게 알려 주세요.

## 1. 프로그램
- [ ] Claude 데스크톱 앱 설치 → 교회 계정으로 로그인.
- [ ] Git 설치(https://git-scm.com, 기본값으로 다음만 누르기).
- [ ] Python 3.10 이상 설치("Add python.exe to PATH" 체크).

## 2. GitHub 권한 (이 저장소 하나만)
- [ ] github.com → Settings → Developer settings → Fine-grained tokens → Generate new token.
  - Repository access: Only select repositories → `yangs777/hansam-bible`
  - Permissions → Contents: Read and write (나머지는 없음)
  - 만료: 90일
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
