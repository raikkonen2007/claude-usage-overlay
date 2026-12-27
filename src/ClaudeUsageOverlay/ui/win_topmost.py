"""
Windows에게 직접 '항상 위' 상태를 묻고, 풀려 있으면 되돌리는 파일.

Qt는 우리가 '항상 위'를 켰다는 것만 기억한다. Windows나 다른 프로그램이 나중에 풀어 버리면 Qt는 모르기 때문에,
핀 버튼은 켜져 있는데 창은 다른 창에 가려지는 일이 생긴다. 그래서 실제 상태를 Windows에 직접 확인한다.
"""
import ctypes
from ctypes import wintypes

# Windows가 정해 둔 숫자들 (Microsoft 문서의 이름 그대로)
GWL_EXSTYLE = -20         # 창의 추가 속성을 읽겠다는 뜻
WS_EX_TOPMOST = 0x8       # 추가 속성 중 '항상 위'를 나타내는 칸
HWND_TOPMOST = -1         # 창을 '항상 위' 묶음으로 옮기라는 뜻
HWND_NOTOPMOST = -2       # 창을 보통 창 묶음의 맨 앞으로 옮기라는 뜻
KEEP_AS_IS = 0x1 | 0x2 | 0x10   # 크기와 위치는 그대로, 지금 쓰던 창의 입력도 뺏지 않기

# 인자 종류를 알려 줘야 64비트에서 창 번호가 잘리지 않는다
_user32 = ctypes.WinDLL("user32")
_user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND] + [ctypes.c_int] * 4 + [wintypes.UINT]


def is_topmost(hwnd: int) -> bool:
    """이 창이 Windows에서 실제로 '항상 위' 상태인지."""
    return bool(_user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)


def restore_topmost(hwnd: int) -> None:
    """'항상 위'가 풀려 있으면 다시 켠다. 이미 켜져 있으면 아무것도 하지 않는다."""
    if is_topmost(hwnd):
        return
    # 바로 켜라고 하면 Windows가 성공이라고 답하고도 무시할 때가 있다.
    # 보통 창 맨 앞으로 한 번 옮긴 뒤 켜면 항상 적용됐다.
    for place in (HWND_NOTOPMOST, HWND_TOPMOST):
        _user32.SetWindowPos(hwnd, place, 0, 0, 0, 0, KEEP_AS_IS)
