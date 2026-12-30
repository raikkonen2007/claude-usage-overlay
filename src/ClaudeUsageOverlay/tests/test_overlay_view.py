"""
오버레이 창(View) 자체 테스트: Alt+F4처럼 창만 닫아도 프로그램까지 끝나는지,
핀 버튼을 눌러도 창이 깜빡이지 않는지, '항상 위'가 실제로 켜지고 꺼지는지 확인한다.
예전에 닫은 창 5개가 숨은 채로 계속 서버에 물어서, 1시간 동안 요청 제한에 걸린 적이 있다.
실행: python src/ClaudeUsageOverlay/tests/test_overlay_view.py  → "OK"가 나오면 통과.
"""
import os
import sys

# 진짜 화면에는 창을 띄우지 않고, 메모리 안에서만 그려 확인한다
os.environ["QT_QPA_PLATFORM"] = "offscreen"
# 어디서 실행하든 프로그램 폴더(src/ClaudeUsageOverlay)의 data, ui 패키지를 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from data import settings_store
from ui.overlay_view import OverlayView
from ui.viewmodel import OverlayViewModel

# 이 PC의 진짜 설정 파일과 서버를 건드리지 않게, 저장·조회를 아무 일도 안 하는 것으로 바꾼다
settings_store.load = lambda: dict(settings_store.DEFAULTS)
settings_store.save = lambda settings: None
OverlayViewModel.refresh_async = lambda self, force=False: None

app = QApplication([])
view = OverlayView(OverlayViewModel())
view.show()

# 게이지는 1초마다 값을 받지만, 값·색·바탕색 중 하나라도 바뀌었을 때만 다시 그린다
gauge, drawn = view.rows[0][1], []
gauge.update = lambda: drawn.append(True)
for value, times in (((42, "#4caf50", "#555555"), 1), ((42, "#4caf50", "#555555"), 1), ((43, "#4caf50", "#555555"), 2),
                     ((43, "#ffc107", "#555555"), 3), ((43, "#ffc107", "#cccccc"), 4)):
    gauge.set_value(*value)
    assert len(drawn) == times, f"게이지를 {times}번 그려야 하는데 {len(drawn)}번 그림: {value}"
del gauge.update

# 핀 버튼을 눌렀을 때 창을 숨기면 화면에서 깜빡이고, 프로그램이 끝날 수도 있다. 숨긴 횟수가 0이어야 한다
hidden = []
view.hideEvent = lambda e: hidden.append(True)
view._on_topmost()
assert not hidden and view.isVisible(), "핀 버튼을 눌렀더니 창이 숨었다 다시 뜸 (깜빡임)"
alive = []


def _close():
    """핀 버튼을 누른 뒤에도 살아 있었다고 적고, 창을 닫는다."""
    alive.append(True)
    view.close()


QTimer.singleShot(200, _close)
QTimer.singleShot(3000, lambda: app.exit(1))   # 3초가 지나도 안 끝나면 실패로 끝낸다
assert app.exec() == 0, "창을 닫았는데 프로그램이 숨은 채로 남음"
assert alive, "핀 버튼을 눌렀더니 프로그램이 끝남"

# '항상 위': 화면에 안 보이는 진짜 Windows 창을 하나 만들어, 실제로 켜지고 꺼지는지 본다
import ctypes
from ctypes import wintypes

from ui import win_topmost

user32 = ctypes.WinDLL("user32")
user32.CreateWindowExW.restype = wintypes.HWND
hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 10, 10, None, None, None, None)
assert hwnd and not win_topmost.is_topmost(hwnd)      # 처음엔 '항상 위'가 아니다
for on in (True, False, True):
    win_topmost.set_topmost(hwnd, on)
    assert win_topmost.is_topmost(hwnd) == on, f"'항상 위'가 {on}으로 바뀌지 않음"

# '항상 위' 표시는 켜져 있는데 순서만 보통 창 아래로 내려간 상태: 표시만 보면 놓친다.
# Windows가 이 상태를 일부러 만들지 못하게 막으므로, 위에 띄운 다른 '항상 위' 창을 보통 창이라고 속여서 확인한다
other = user32.CreateWindowExW(0x8 | 0x80 | 0x08000000, "STATIC", None, 0x90000000, -30000, -30000, 1, 1,
                               None, None, None, None)   # 화면 밖의 1픽셀 창이라 눈에 보이지 않는다
real_is_topmost = win_topmost.is_topmost
assert win_topmost.is_on_top(hwnd)                    # 위에 다른 '항상 위' 창만 있으면 정상이다
win_topmost.is_topmost = lambda h: h != other and real_is_topmost(h)
assert not win_topmost.is_on_top(hwnd), "보통 창 아래에 있는데 알아채지 못함"
win_topmost.set_topmost(hwnd, True)
assert win_topmost.is_on_top(hwnd), "보통 창 아래에서 다시 올라오지 못함"
win_topmost.is_topmost = real_is_topmost
user32.DestroyWindow(wintypes.HWND(other))
user32.DestroyWindow(wintypes.HWND(hwnd))
print("OK")
