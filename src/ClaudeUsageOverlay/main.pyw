"""
진입점: 더블클릭하면 콘솔 창 없이 오버레이가 뜬다 (.pyw 확장자 덕분).
ViewModel과 View를 만들어 연결하고 Qt 이벤트 루프를 돌린다.
"""
import os
import sys

# 어디서 실행하든 같은 폴더의 모듈을 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QSharedMemory
from PySide6.QtWidgets import QApplication

from ui.overlay_view import OverlayView
from ui.viewmodel import OverlayViewModel


def main():
    """창을 만들고 실행한다."""
    app = QApplication(sys.argv)
    # 두 개가 켜지면 서버 요청도 두 배가 되므로, 이미 켜져 있으면 새로 켠 쪽을 바로 끝낸다.
    # 같은 이름의 공유 메모리는 하나만 만들 수 있고, 프로그램이 강제로 꺼져도 Windows가 알아서 치운다.
    only_one = QSharedMemory("ClaudeUsageOverlay-single-instance")
    if not only_one.create(1) and only_one.error() == QSharedMemory.SharedMemoryError.AlreadyExists:
        return
    view = OverlayView(OverlayViewModel())
    view.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
