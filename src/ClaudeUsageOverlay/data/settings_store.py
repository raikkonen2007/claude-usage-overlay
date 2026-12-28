"""
설정 저장 파일: 창 위치와 '항상 위' 상태를 json 파일에 저장하고 불러온다.
다음에 실행할 때 창이 같은 자리, 같은 상태로 뜨게 하기 위함이다.
"""
import json
import os

# %AppData%\ClaudeUsageOverlay\settings.json 에 둔다.
# exe로 실행하면 프로그램 폴더가 매번 임시 폴더로 풀리므로, 코드 옆에 두면 설정이 사라지기 때문.
SETTINGS_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ClaudeUsageOverlay")
SETTINGS_PATH = os.path.join(SETTINGS_DIR, "settings.json")

# 처음 실행하거나 파일이 깨졌을 때 쓰는 기본값.
# alpha = 배경 불투명도(0~1), text_color = "white" 또는 "black", scale = 화면 배율
DEFAULTS = {"x": 40, "y": 40, "topmost": True, "alpha": 0.85, "text_color": "white", "scale": 1.0}

# 항목마다 쓸 수 있는 값의 조건. 파일을 직접 고치다 틀린 값이 들어가면 창이 아예 안 뜨거나 화면보다 커질 수 있다.
# type()으로 정확히 비교하는 이유: Python에서는 true/false도 숫자(1/0)로 통하기 때문이다
VALID = {
    "x": lambda v: type(v) is int and abs(v) <= 100_000,   # 어떤 모니터 배치보다도 넉넉한 범위
    "y": lambda v: type(v) is int and abs(v) <= 100_000,
    "topmost": lambda v: type(v) is bool,
    "alpha": lambda v: type(v) in (int, float) and 0 <= v <= 1,
    "text_color": lambda v: v in ("white", "black"),
    "scale": lambda v: type(v) in (int, float) and 0.6 <= v <= 3.0,
}


def load() -> dict:
    """저장된 설정을 읽는다. 파일이 없거나 깨졌으면 기본값을, 일부 값만 이상하면 그 항목만 기본값으로 돌려준다."""
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        return {key: saved[key] if key in saved and VALID[key](saved[key]) else default
                for key, default in DEFAULTS.items()}
    except (OSError, ValueError, TypeError):  # TypeError: json이지만 {...} 모양이 아닐 때 (예: null)
        return dict(DEFAULTS)


def save(settings: dict) -> None:
    """설정을 파일에 쓴다. 쓰기에 실패해도 프로그램은 계속 돌아가게 무시한다."""
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)  # 처음 저장할 때 폴더가 없으면 만든다
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f)
    except OSError:
        pass
