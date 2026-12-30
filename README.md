<h1 align="center">ClaudeUsageOverlay</h1>

<p align="center">Claude 요금제의 <b>5시간 한도</b>와 <b>주간 한도</b> 사용률을 화면 위에 띄워 주는 Windows용 오버레이<br><i>한도에 얼마나 가까운지, 언제 초기화되는지 작업하면서 한눈에 볼 수 있습니다.</i></p>

<p align="center">
  <a href="https://github.com/raikkonen2007/claude-usage-overlay/releases/latest/download/ClaudeUsageOverlay-win-x64.zip"><img src="https://img.shields.io/badge/Download-ClaudeUsageOverlay-green.svg?style=flat&logo=download" alt="Download"/></a>
  <a href="https://github.com/raikkonen2007/claude-usage-overlay/releases/latest"><img src="https://img.shields.io/github/v/release/raikkonen2007/claude-usage-overlay?style=flat" alt="Release"/></a>
  <a href="https://github.com/raikkonen2007/claude-usage-overlay/actions/workflows/build.yml"><img src="https://github.com/raikkonen2007/claude-usage-overlay/actions/workflows/build.yml/badge.svg" alt="Build"/></a>
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?style=flat&logo=windows" alt="Platform"/>
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python"/>
</p>

---

## 목차

- [주요 기능](#주요-기능)
- [설치 및 제거](#설치-및-제거)
- [사용법](#사용법)
- [데이터 출처](#데이터-출처)
- [설정](#설정)
- [FAQ](#faq)
- [빌드 및 배포](#빌드-및-배포)
- [사용한 구성 요소](#사용한-구성-요소)

## 주요 기능

- **5시간·주간 한도 표시**: 사용률 막대와 원형 게이지, 초기화까지 남은 시간
- **색으로 경고**: 50% 미만 초록, 50~80% 노랑, 80~95% 주황, 95% 이상 빨강
- **배경만 반투명**: 슬라이더로 배경 투명도를 0~100% 조절해도 글자와 막대는 선명하게 유지
- **글자색 전환**: 흰색/검은색 (배경색도 함께 바뀜)
- **항상 위**: 핀 버튼으로 켜고 끄기
- **전체 확대/축소**: 오른쪽 아래 모서리를 끌어 0.6~3배
- **위치·설정 기억**: 다음 실행 때 같은 자리, 같은 모양으로 표시
- 단일 실행파일, 설치 불필요, 작업 표시줄을 차지하지 않음

## 설치 및 제거

### 설치

1. 아래 중 하나를 받습니다.
   - **[`ClaudeUsageOverlay-win-x64.zip`](https://github.com/raikkonen2007/claude-usage-overlay/releases/latest/download/ClaudeUsageOverlay-win-x64.zip)** (약 31MB): 최신 빌드입니다. Python 없이 실행됩니다.
   - **[Releases](https://github.com/raikkonen2007/claude-usage-overlay/releases)**: 버전별 배포판입니다.
2. **새 폴더를 만들어** 그 안에 압축을 풉니다. 다운로드 폴더처럼 다른 파일이 섞인 곳에 바로 풀지 마세요. Windows는 exe 옆에 있는 DLL을 먼저 읽기 때문에, 가짜 DLL이 섞여 있으면 함께 실행될 수 있습니다. 옆에 DLL이 있으면 오버레이는 켜지지 않고 안내 창을 띄웁니다.
3. `ClaudeUsageOverlay.exe`를 실행합니다.

> **참고:** 서명되지 않은 실행파일이라 처음 실행할 때 "Windows의 PC 보호" 창이 뜰 수 있습니다. **추가 정보 → 실행**을 누르세요.

> **진짜 파일인지 확인하기 (선택):** v0.1.13부터는 이 저장소에서 빌드한 파일이라는 증명이 함께 올라갑니다. [GitHub CLI](https://cli.github.com/)에서 `gh attestation verify ClaudeUsageOverlay-win-x64.zip --repo raikkonen2007/claude-usage-overlay`를 실행해 확인할 수 있습니다.

**필요한 것:** Windows 10/11 64비트, **터미널이나 VS Code의 [Claude Code](https://claude.com/claude-code)에 한 번 로그인한 상태** (그때 저장된 로그인 토큰과 사용량을 씁니다)

| 쓰는 프로그램 | 오버레이 |
|---|---|
| VS Code나 터미널의 Claude Code | 바로 됩니다. |
| Claude 데스크톱 앱도 함께 사용 | 됩니다. 토큰이 만료되면 데스크톱 앱에 들어 있는 Claude Code로 자동 갱신합니다. |
| Claude 데스크톱 앱만 사용 | 데스크톱 앱의 로그인은 오버레이가 읽을 수 없습니다. [터미널용 Claude Code](https://code.claude.com/docs/en/setup)를 설치하고 한 번 로그인해 주세요. VS Code는 없어도 됩니다. |

> **설치 전에 확인하세요 (약관):** 이 프로그램은 Claude Code의 로그인 토큰으로 본인의 사용량을 조회하는 비공식 도구입니다. Anthropic의 [공식 문서](https://code.claude.com/docs/en/legal-and-compliance)는 구독 로그인이 Claude Code와 Anthropic 자체 앱의 일반적인 사용을 위한 것이라고 설명하며, 이런 조회 도구가 허용되는지는 따로 밝히지 않습니다. Anthropic이 예고 없이 제한할 수 있으니, 이 점을 이해하고 사용 여부를 직접 판단하세요.

### 제거

포터블 프로그램이므로 폴더를 지우면 됩니다.

> **참고:** 설정은 `%AppData%\ClaudeUsageOverlay`에 있습니다. 완전히 지우려면 이 폴더도 삭제하세요.

## 사용법

1. 실행하면 화면 왼쪽 위에 작은 창이 뜨고, 바로 사용량을 불러옵니다.
2. 창을 원하는 자리로 끌어다 놓습니다. 위치는 저장됩니다.
3. 끝낼 때는 오른쪽 위 **X** 버튼을 누르거나, 창을 우클릭하고 **종료**를 누릅니다.

| 동작 | 기능 |
|---|---|
| 창 아무 곳이나 끌기 | 창 옮기기 |
| 오른쪽 아래 모서리 끌기 | 전체 확대/축소 (0.6~3배) |
| 맨 위 슬라이더 | 배경 투명도 (마우스를 올리면 손잡이가 보임) |
| `A` 버튼 | 글자색 흰색 ↔ 검은색 |
| 핀 버튼 | 항상 위 켜기/끄기 (켜지면 핀이 아래로 기울고, 버튼에 반투명 배경과 테두리가 생김). 끄면 다른 창을 클릭할 때부터 그 창에 가려집니다. |
| 새로고침 버튼 (둥근 화살표) | 지금 새로고침 |
| X 버튼, Alt+F4 | 종료 |
| 우클릭 | 지금 새로고침 / 종료 |

<details>
<summary>막대 색상</summary>

| 색 | 의미 |
|---|---|
| 초록 | 50% 미만 |
| 노랑 | 50% 이상 80% 미만 |
| 주황 | 80% 이상 95% 미만 |
| 빨강 | 95% 이상 |

</details>

## 데이터 출처

- 10초마다 먼저 **Claude Code가 저장해 둔 사용량**(`~/.claude.json`)을 읽습니다. 네트워크를 쓰지 않습니다.
- 그 값이 **2분보다 오래됐을 때만** Anthropic 서버에 직접 조회합니다. 그래서 서버 요청은 **최대 2분에 1번**입니다.
- 새로고침 버튼이나 우클릭 → **지금 새로고침**을 누르면 2분을 기다리지 않고 바로 서버에 조회합니다. 연타로 막히지 않도록 **1분에 1번**까지만 동작합니다.
- 토큰 만료나 인터넷 끊김 같은 오류가 나면 2분 뒤에 자동으로 다시 시도합니다.
- 서버가 막으면(HTTP 429) **1분 → 2분 → 4분 → 8분 → 16분 → 최대 30분** 기다렸다가 다시 시도합니다. 서버가 더 긴 대기 시간을 알려 주면 그만큼(최대 1시간) 기다립니다. 그동안에도 마지막 숫자는 계속 보여 주고, 창 아래에 "0h 12m 전 기준 · 요청 제한"을 표시합니다.
- 한 번 막히면 그 뒤 **1시간 동안은 조회 간격을 5분**으로 늘려 다시 막히는 것을 줄입니다. 1시간이 지나면 2분으로 돌아옵니다.
- 초기화 시각이 지난 한도는 0%로 표시합니다.
- 마지막으로 받은 값이 **하루 넘게** 지났으면 숫자 대신 `?`로 표시합니다. 새 값을 받으면 숫자로 돌아옵니다.
- 프로그램은 하나만 켜집니다. 이미 켜져 있을 때 다시 실행하면 새로 켠 쪽이 바로 끝납니다.
- 로그인 토큰은 매번 Claude Code의 저장 파일(`~/.claude/.credentials.json`)에서 새로 읽습니다. 토큰은 Anthropic 서버에만 보내고, 이미 만료된 토큰은 보내지 않습니다.
- 토큰은 약 8시간마다 만료됩니다. 만료되면 이 PC에 있는 Claude Code를 **창 없이 잠깐 켜서** 사용량 보기 명령(`/usage`)을 실행하고, Claude Code가 스스로 토큰을 갱신하게 합니다. 데스크톱 앱, VS Code, 터미널 순서로 찾아 처음 발견한 것을 씁니다. 오버레이가 토큰을 **직접 갱신하지는 않습니다.** Claude Code의 로그인이 풀릴 수 있기 때문입니다.
- 갱신이 안 되면 안내를 띄우고 10분 뒤에 다시 해 봅니다. 새로고침 버튼을 누르면 바로 다시 해 봅니다.
- 사용량 조회와 토큰 갱신은 AI에게 메시지를 보내는 것이 아니라서 **사용량 한도를 쓰지 않습니다.**

> **주의:** Anthropic이 공개하지 않은 내부 주소(`/api/oauth/usage`), Claude Code의 캐시 형식과 설치 위치에 기대고 있습니다. 언제든 바뀌거나 막힐 수 있습니다.

## 설정

모든 항목은 창에서 바로 바꿀 수 있고, `%AppData%\ClaudeUsageOverlay\settings.json`에 저장됩니다.

| 항목 | 기본값 | 설명 |
|---|---|---|
| `x` / `y` | 40 / 40 | 창 위치 (화면 밖이면 주 모니터 왼쪽 위로 되돌림) |
| `topmost` | true | 항상 위 |
| `alpha` | 0.85 | 배경 불투명도 (0~1) |
| `text_color` | `white` | 글자색 (`white` / `black`) |
| `scale` | 1.0 | 화면 배율 (0.6~3.0) |

에러 기록은 같은 폴더의 `errors.log`에 남습니다. 약 200KB가 넘으면 `errors.old.log`로 옮기고 새로 시작합니다.

## FAQ

<details>
<summary>"토큰 만료: 터미널이나 VS Code의 Claude Code를 켜세요"라고 나와요</summary>

로그인 토큰이 만료됐는데 자동 갱신도 되지 않은 상태입니다. 인터넷이 연결돼 있는지 보고 새로고침 버튼을 눌러 보세요. 그래도 나오면 터미널이나 VS Code에서 Claude Code를 켜 주세요. 로그인하라고 나오면 다시 로그인합니다. 자동 갱신이 안 된 이유는 `errors.log`에 적혀 있습니다.

데스크톱 앱에서 Claude Code를 쓰고 있어도 이 토큰은 갱신되지 않습니다. 데스크톱 앱은 로그인을 따로 관리하기 때문입니다.
</details>

<details>
<summary>"로그인 정보 없음"이라고 나와요</summary>

이 PC에 Claude Code의 로그인 파일(`~/.claude/.credentials.json`)이 없습니다. 데스크톱 앱만 쓰는 경우에 그럴 수 있습니다. [터미널용 Claude Code](https://code.claude.com/docs/en/setup)를 설치하고 터미널에서 `claude`를 실행해 한 번 로그인하세요. 그 뒤에는 오버레이가 토큰을 자동으로 갱신합니다.
</details>

<details>
<summary>"0h 12m 전 기준 · 요청 제한"이 계속 떠요</summary>

같은 계정 토큰을 쓰는 Claude Code(터미널, VS Code, 데스크톱 앱)가 여러 개 떠 있으면 서버 조회 한도를 함께 나눠 씁니다. 오버레이는 대기 시간이 끝날 때마다 한 번씩만 다시 시도하니 기다리면 풀립니다. 정확한 현재 값은 claude.ai의 설정 → 사용량에서 볼 수 있습니다.
</details>

<details>
<summary>"조회 실패: HTTP 5xx"가 나와요</summary>

Anthropic 서버의 일시적인 오류입니다. 자동으로 다시 시도합니다. 계속되면 내부 주소가 바뀌었을 수 있으니 [Issues](https://github.com/raikkonen2007/claude-usage-overlay/issues)에 남겨 주세요.
</details>

<details>
<summary>에러가 언제, 왜 났는지 보고 싶어요</summary>

`%AppData%\ClaudeUsageOverlay\errors.log`를 메모장으로 여세요. 에러가 난 시각과 이유, 정상으로 돌아온 시각이 한 줄씩 적혀 있습니다. 같은 에러가 이어지면 처음 한 번만 적습니다. 로그인 토큰은 적지 않습니다.
</details>

<details>
<summary>창이 안 보여요</summary>

모니터 구성이 바뀌어 저장된 위치가 화면 밖이면 자동으로 주 모니터 왼쪽 위로 옮깁니다. 그래도 안 보이면 `%AppData%\ClaudeUsageOverlay\settings.json`을 지우고 다시 실행하세요.
</details>

<details>
<summary>배경을 0%로 내렸더니 창을 잡기 어려워요</summary>

배경이 완전히 투명해도 글자, 막대, 버튼 위를 잡으면 끌 수 있습니다. 슬라이더를 다시 올려 주세요.
</details>

## 빌드 및 배포

```bash
pip install -r src/ClaudeUsageOverlay/requirements.txt      # 버전이 고정된 패키지 설치
python src/ClaudeUsageOverlay/main.pyw                      # 바로 실행
python src/ClaudeUsageOverlay/tests/test_viewmodel.py       # 테스트 (계산, 서버 조회)
python src/ClaudeUsageOverlay/tests/test_overlay_view.py    # 테스트 (창)
python src/ClaudeUsageOverlay/tests/test_startup_guard.py   # 테스트 (시작 검사)
pyinstaller --onefile --windowed --name ClaudeUsageOverlay --paths src/ClaudeUsageOverlay --runtime-hook src/ClaudeUsageOverlay/startup_guard.py src/ClaudeUsageOverlay/main.pyw
```

Python 3.10 이상이 필요합니다. exe에는 빌드에 쓴 Python이 함께 들어가므로, 직접 빌드할 때는 배포판과 같은 3.14의 최신 버전을 쓰세요.

<details>
<summary>폴더 구성</summary>

```
src/ClaudeUsageOverlay/
├─ main.pyw          진입점
├─ startup_guard.py  시작 검사 (exe 옆에 DLL이 있으면 켜지 않음)
├─ data/             사용량 읽기 (Claude Code 캐시, Anthropic 서버), 토큰 갱신 맡기기, 설정 저장, 에러 기록
├─ ui/               ViewModel, 오버레이 창 (PySide6)
└─ tests/            자체 테스트
```

</details>

새 버전은 GitHub Actions가 빌드해서 [Releases](https://github.com/raikkonen2007/claude-usage-overlay/releases)에 올립니다.

- **웹에서:** [Actions → Release](https://github.com/raikkonen2007/claude-usage-overlay/actions/workflows/release.yml) → **Run workflow** → 버전(예: `v0.1.1`) 입력 → 실행
- **명령줄에서:**

  ```bash
  git tag v0.1.1
  git push origin v0.1.1
  ```

## 사용한 구성 요소

- [Python](https://www.python.org/) / [PySide6](https://doc.qt.io/qtforpython-6/) (Qt for Python)
- [PyInstaller](https://pyinstaller.org/): 단일 실행파일 빌드
- Claude Code의 사용량 캐시(`~/.claude.json`)와 Anthropic 사용량 조회 주소 (비공식)
