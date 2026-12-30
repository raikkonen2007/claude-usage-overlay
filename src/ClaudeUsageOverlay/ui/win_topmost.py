"""
Windows에게 직접 '항상 위' 상태를 묻고, 켜고 끄는 파일. Qt 기능을 쓰지 않는 이유는 두 가지다.

- Qt로 바꾸면 창을 숨겼다가 다시 띄워서, 핀 버튼을 누를 때마다 창이 깜빡인다.
- Qt는 우리가 켰다는 것만 기억한다. Windows나 다른 프로그램이 나중에 풀어 버리면 모르기 때문에,
  핀 버튼은 켜져 있는데 창은 다른 창에 가려지는 일이 생긴다.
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
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)   # EnumWindows가 창마다 부를 함수의 모양


def is_topmost(hwnd: int) -> bool:
    """이 창에 '항상 위' 표시가 켜져 있는지. 표시만 보는 것이라, 실제로 위에 있는지는 is_on_top으로 확인한다."""
    return bool(_user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)


def is_on_top(hwnd: int) -> bool:
    """이 창이 정말로 보통 창들보다 위에 있는지.
    표시는 켜져 있는데 순서만 보통 창들 아래로 내려가 있던 적이 있다 (2026-12-30, 작업 표시줄도 함께 내려가 있었다)."""
    if not is_topmost(hwnd):
        return False
    below_ordinary = False

    def look(other, _):
        """맨 위 창부터 차례로 불린다. 우리 창보다 먼저 보통 창이 나오면 순서가 꼬인 것이다. False를 돌려주면 그만 본다."""
        nonlocal below_ordinary
        if other == hwnd:
            return False
        below_ordinary = bool(_user32.IsWindowVisible(other)) and not is_topmost(other)
        return not below_ordinary

    _user32.EnumWindows(_EnumProc(look), 0)
    return not below_ordinary


def set_topmost(hwnd: int, on: bool) -> None:
    """'항상 위'를 켜거나 끈다. 이미 원하는 상태면 아무것도 하지 않는다."""
    if not on:
        if is_topmost(hwnd):
            _user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, KEEP_AS_IS)
        return
    # 켤 때: 바로 켜라고 하면 Windows가 성공이라고 답하고도 무시할 때가 있다.
    # 그러면 보통 창 맨 앞으로 한 번 옮긴 뒤 다시 켠다. 한 단계마다 정말 위로 갔는지 보고, 됐으면 멈춘다.
    for place in (HWND_TOPMOST, HWND_NOTOPMOST, HWND_TOPMOST):
        if is_on_top(hwnd):
            return
        _user32.SetWindowPos(hwnd, place, 0, 0, 0, 0, KEEP_AS_IS)
