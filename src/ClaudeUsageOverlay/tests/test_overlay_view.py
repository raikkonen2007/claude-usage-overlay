"""
오버레이 창(View) 자체 테스트: Alt+F4처럼 창만 닫아도 프로그램까지 끝나는지,
'항상 위'가 바깥에서 풀렸을 때 되돌리는지 확인한다.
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

# 핀 버튼은 창을 숨겼다가 다시 띄우는데, 이때는 프로그램이 끝나면 안 된다
view._on_topmost()
alive = []


def _close():
    """핀 버튼을 누른 뒤에도 살아 있었다고 적고, 창을 닫는다."""
    alive.append(True)
    view.close()


QTimer.singleShot(200, _close)
QTimer.singleShot(3000, lambda: app.exit(1))   # 3초가 지나도 안 끝나면 실패로 끝낸다
assert app.exec() == 0, "창을 닫았는데 프로그램이 숨은 채로 남음"
assert alive, "핀 버튼을 눌렀더니 프로그램이 끝남"

# '항상 위' 복구: 화면에 안 보이는 진짜 Windows 창을 하나 만들어, 풀린 상태에서 다시 켜지는지 본다
import ctypes
from ctypes import wintypes

from ui import win_topmost

user32 = ctypes.WinDLL("user32")
user32.CreateWindowExW.restype = wintypes.HWND
hwnd = user32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 10, 10, None, None, None, None)
assert hwnd and not win_topmost.is_topmost(hwnd)      # 처음엔 '항상 위'가 아니다
win_topmost.restore_topmost(hwnd)
assert win_topmost.is_topmost(hwnd), "풀린 '항상 위'를 되돌리지 못함"
user32.DestroyWindow(wintypes.HWND(hwnd))
print("OK")
