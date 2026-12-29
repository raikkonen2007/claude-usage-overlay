"""
토큰 갱신 맡기기: 로그인 토큰이 만료되면, 이 PC에 이미 있는 Claude Code를 창 없이 잠깐 켜서 스스로 갱신하게 한다.

토큰은 약 8시간마다 만료된다. VS Code나 터미널의 Claude Code는 켜질 때 토큰 파일을 갱신하지만,
데스크톱 앱은 그 파일을 갱신하지 않아서 데스크톱 앱만 쓰면 오버레이가 계속 '토큰 만료'에 머문다.
오버레이가 토큰을 직접 갱신하면 Claude Code의 로그인이 풀릴 수 있으므로, 토큰의 주인인 Claude Code에게 맡긴다.

쓰는 명령은 '/usage'(사용량 보기)다. AI에게 메시지를 보내지 않고, 끝나면 ~/.claude.json의 사용량도 새로 저장된다.
"""
import glob
import os
import subprocess

from data import settings_store

# Claude Code를 찾을 곳: (시작 폴더가 적힌 환경 변수, 그 아래 위치). 위에서부터 찾아 처음 발견한 것을 쓴다.
# shortcut: 설치 위치가 바뀌면 찾지 못한다, 그때 이 목록만 고치면 된다.
PLACES = (
    ("LOCALAPPDATA", r"Claude-Data\*\claude-code\*\*\claude.exe"),                                  # 데스크톱 앱
    ("USERPROFILE", r".vscode\extensions\anthropic.claude-code-*\resources\native-binary\claude.exe"),  # VS Code
    ("USERPROFILE", r".local\bin\claude.exe"),                                                      # 터미널
)

# 사용량만 묻고 끝낸다. 뒤의 옵션들은 사용자의 설정·플러그인·도구를 불러오지 않고, 대화 기록도 남기지 않게 한다
COMMAND = ("-p", "/usage", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--tools", "")

WAIT_SEC = 60     # 보통 3초쯤 걸린다. 이보다 오래 걸리면 기다리기를 그만둔다 (끄지는 않는다)

_running = None   # 마지막으로 켠 Claude Code. 아직 안 끝났는데 또 켜지 않으려고 기억한다


def find_claude():
    """이 PC에 있는 Claude Code 실행 파일의 위치를 찾는다. 한 곳에 여러 버전이 있으면 가장 새것, 없으면 None."""
    for variable, place in PLACES:
        folder = os.environ.get(variable)
        found = glob.glob(os.path.join(glob.escape(folder), place)) if folder else []
        if found:
            return max(found, key=os.path.getmtime)
    return None


def renew_login() -> str:
    """Claude Code를 켜서 토큰을 갱신하게 하고 끝날 때까지 기다린다. 문제가 없으면 빈 글, 있으면 이유를 돌려준다.
    정말 갱신됐는지는 토큰 파일을 다시 읽는 쪽(usage_api)이 판단한다."""
    global _running
    if _running and _running.poll() is None:
        return "앞서 켠 Claude Code가 아직 끝나지 않음"
    exe = find_claude()
    if not exe:
        return "Claude Code를 찾지 못함"
    # 환경 변수에 다른 로그인 정보나 설정이 있으면 그쪽을 쓰느라 토큰 파일을 갱신하지 않을 수 있어 뺀다
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("CLAUDE", "ANTHROPIC"))}
    try:
        os.makedirs(settings_store.SETTINGS_DIR, exist_ok=True)  # 작업 폴더로 쓴다 (우리 파일만 있는 곳)
        # 출력을 받지 않는 이유: 받는 중에 오버레이를 끄면 Claude Code까지 중간에 멈출 수 있다
        _running = subprocess.Popen([exe, *COMMAND], cwd=settings_store.SETTINGS_DIR, env=env,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        code = _running.wait(WAIT_SEC)
    except OSError as e:
        return f"Claude Code를 켜지 못함, {type(e).__name__}"
    except subprocess.TimeoutExpired:
        # 강제로 끄지 않는다. 새 토큰을 받고 저장하기 전에 꺼지면 로그인이 풀릴 수 있다
        return f"Claude Code가 {WAIT_SEC}초 안에 끝나지 않음"
    return f"Claude Code 종료 코드 {code}" if code else ""
