"""
View: PySide6(Qt)로 그리는 오버레이 창.

- 테두리 없는 작은 창, 아무 곳이나 끌어서 이동
- 오른쪽 아래 모서리를 끌면 전체(글자·로고·막대·버튼)를 같은 비율로 확대/축소
- 맨 위 줄: 클로드 로고 + 제목 + 배경 투명도 슬라이더 + 글자색(흰/검) 버튼
  + 아이콘 버튼(항상 위 / 새로고침 / 종료)
- 배경만 반투명하게 칠하고 글자·막대는 그대로 선명하게 둔다 (Qt의 투명 배경 기능 사용)
- 우클릭 메뉴: 지금 새로고침 / 종료
화면은 ViewModel이 준 값을 그리기만 하고, 계산은 하지 않는다.
"""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QLabel, QLayout,
                               QMenu, QPushButton, QSlider, QStyle, QStyleOptionButton, QStylePainter,
                               QVBoxLayout, QWidget)

from ui import win_topmost

REFRESH_MS = 10_000   # 10초마다 캐시를 다시 읽는다. 서버에는 데이터가 2분보다 오래됐을 때만 묻는다 (ViewModel이 판단)
REDRAW_MS = 1_000     # 남은 시간 표시를 1초마다 다시 그림
GRIP = 12             # 오른쪽 아래 크기 조절 손잡이 크기(px, 배율 1 기준)
CLAUDE_ORANGE = QColor("#D97757")
HANDLE_BLUE = "#3b82f6"

# 글자색에 맞춰 배경색도 바꾼다: 흰 글자엔 어두운 배경, 검은 글자엔 밝은 배경 (읽기 쉽게)
# groove = 슬라이더 가로 막대 색: 글자색에 투명도 40%(불투명 60%)를 준 것
# hover, on = 버튼에 마우스를 올렸을 때, 핀이 켜졌을 때의 반투명 배경. 글자색으로 만든다.
#   회색으로 하면 밝은 배경화면이 비쳐 창도 회색으로 보일 때 묻혀서, 눌러도 변화가 안 보인다.
THEMES = {
    "white": {"text": "#ffffff", "dim": "#aaaaaa", "bg": (30, 30, 30), "track": "#555555",
              "groove": "rgba(255,255,255,153)", "hover": "rgba(255,255,255,40)", "on": "rgba(255,255,255,90)"},
    "black": {"text": "#000000", "dim": "#555555", "bg": (245, 245, 245), "track": "#cccccc",
              "groove": "rgba(0,0,0,153)", "hover": "rgba(0,0,0,40)", "on": "rgba(0,0,0,90)"},
}


class ClaudeLogo(QWidget):
    """클로드 로고(주황색 방사형 별 모양)를 직접 그리는 작은 위젯. 이미지 파일이 필요 없다."""

    def paintEvent(self, _):
        """중심에서 바깥으로 뻗는 둥근 선 여러 개를 그려 별 모양을 만든다."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(CLAUDE_ORANGE, self.width() / 8, Qt.SolidLine, Qt.RoundCap))
        c = self.width() / 2
        p.translate(c, c)
        for i in range(12):
            # 선 길이를 번갈아 다르게 해서 손으로 그린 듯한 별 느낌을 낸다
            length = c * (0.95 if i % 2 == 0 else 0.7)
            p.drawLine(QPointF(0, 0), QPointF(0, -length))
            p.rotate(30)


class Bar(QWidget):
    """사용률 막대 하나. 퍼센트만큼 색을 채운다."""

    def __init__(self):
        super().__init__()
        self.percent, self.color, self.track = 0.0, "#4caf50", "#555555"

    def set_value(self, percent, color, track):
        """새 값을 받아 다시 그린다. 1초마다 불리지만 값은 가끔만 바뀌므로, 그대로면 그리지 않는다."""
        if (percent, color, track) != (self.percent, self.color, self.track):
            self.percent, self.color, self.track = percent, color, track
            self.update()

    def paintEvent(self, _):
        """회색 바탕 위에 사용률만큼 색 막대를 그린다."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.height() / 2
        p.setBrush(QColor(self.track))
        p.drawRoundedRect(self.rect(), r, r)
        w = self.width() * min(self.percent, 100) / 100
        if w > 0:
            p.setBrush(QColor(self.color))
            p.drawRoundedRect(0, 0, int(w), self.height(), r, r)


class Ring(Bar):
    """사용률 원형 게이지 하나. 값 받는 방식은 막대(Bar)와 같고, 그리는 모양만 도넛 모양이다."""

    def paintEvent(self, _):
        """회색 원 테두리 위에, 12시 방향부터 시계 방향으로 사용률만큼 색 호(arc)를 그린다."""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        thick = max(2.0, self.width() * 0.3)         # 고리 두께: 게이지 크기의 30% (옆 막대와 무게감을 맞춤)
        box = QRectF(self.rect()).adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        p.setPen(QPen(QColor(self.track), thick))
        p.drawEllipse(box)
        span = int(360 * 16 * min(self.percent, 100) / 100)  # Qt 각도 단위는 1/16도
        if span > 0:
            p.setPen(QPen(QColor(self.color), thick, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(box, 90 * 16, -span)            # 90도 = 12시 방향, 음수 = 시계 방향


class PinButton(QPushButton):
    """핀 버튼. 켜지면 아이콘을 45도 기울여, 핀 끝이 아래쪽에 꽂힌 것처럼 보이게 한다."""

    def paintEvent(self, _):
        """배경은 그대로 그리고, 그 위의 아이콘만 버튼 한가운데를 중심으로 돌려 그린다."""
        p = QStylePainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        p.drawControl(QStyle.CE_PushButtonBevel, opt)
        if self.isChecked():
            c = QRectF(self.rect()).center()
            p.translate(c)
            p.rotate(-45)      # 음수 = 시계 반대 방향: 왼쪽을 향하던 핀 끝이 왼쪽 아래로 내려온다
            p.translate(-c)
        p.drawControl(QStyle.CE_PushButtonLabel, opt)


class OverlayView(QWidget):
    """오버레이 창 하나."""

    def __init__(self, vm):
        super().__init__()
        self.vm = vm
        self._drag_offset = None   # 창 이동 중일 때: 마우스와 창 왼쪽 위 사이 거리
        self._resize_start = None  # 크기 조절 중일 때: (시작 마우스 x, 시작 배율, 시작 창 폭)
        self._setup_window()
        self._build_widgets()
        self._apply_style()
        self._start_timers()

    def _s(self, px):
        """배율 1 기준 크기(px)를 현재 배율에 맞춰 바꾼다."""
        return max(1, round(px * self.vm.settings["scale"]))

    # ---------- 창 기본 설정 ----------
    def _setup_window(self):
        """테두리 없애기, 배경 투명 허용, 작업 표시줄에서 숨기기, 저장된 위치/항상 위 적용."""
        s = self.vm.settings
        flags = Qt.FramelessWindowHint | Qt.Tool
        if s["topmost"]:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        # 창 바탕을 완전히 투명하게 두고, paintEvent에서 원하는 투명도로 직접 칠한다
        self.setAttribute(Qt.WA_TranslucentBackground)
        # 버튼을 누르지 않아도 마우스 움직임을 받아, 모서리에서 커서 모양을 바꾼다
        self.setMouseTracking(True)
        # 저장된 위치가 어느 모니터에도 없으면(보조 모니터를 뺀 경우 등) 주 모니터 왼쪽 위로 되돌린다.
        # 이 창은 작업 표시줄에 안 나오므로, 화면 밖에 뜨면 찾을 방법이 없기 때문.
        x, y = s["x"], s["y"]
        if QGuiApplication.screenAt(QPoint(x + 10, y + 10)) is None:
            top_left = QGuiApplication.primaryScreen().availableGeometry().topLeft()
            x, y = top_left.x() + 40, top_left.y() + 40
        self.move(x, y)

    # ---------- 위젯 ----------
    def _build_widgets(self):
        """맨 위 줄(로고·제목·슬라이더·글자색·📌)과 한도별 줄 2개, 상태 줄을 만든다."""
        self.root = QVBoxLayout(self)
        # 창 크기를 항상 내용물에 딱 맞춘다 (배율이 바뀌거나 상태 줄이 숨겨지면 자동으로 줄어듦)
        self.root.setSizeConstraint(QLayout.SetFixedSize)

        # 맨 위 줄
        self.top = QHBoxLayout()
        self.logo = ClaudeLogo()
        self.top.addWidget(self.logo)
        self.title = QLabel("Claude 사용량")
        self.top.addWidget(self.title)
        self.top.addStretch()

        # 배경 투명도 슬라이더: 0%(투명) ~ 100%(불투명)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(int(self.vm.settings["alpha"] * 100))
        self.slider.setToolTip("배경 투명도")
        self.slider.valueChanged.connect(self._on_alpha)
        # 슬라이더가 0.5초 동안 멈춰 있으면 그때 한 번만 저장한다 (끄는 동안 파일을 수십 번 쓰지 않게).
        # 마우스로 끌든, 휠이나 키보드로 바꾸든 모두 valueChanged를 거치므로 한 곳에서 처리된다.
        self._alpha_save = QTimer(self, singleShot=True, interval=500,
                                  timeout=lambda: self.vm.set_alpha(self.slider.value() / 100))
        # 마우스가 슬라이더 위에 올라오면 파란 손잡이를 보이게 하려고 들어옴/나감 이벤트를 본다
        self.slider.setProperty("hot", False)
        self.slider.installEventFilter(self)
        self.top.addWidget(self.slider)

        # 글자색 버튼: 누를 때마다 흰색 ↔ 검은색
        self.color_btn = QPushButton("A")
        self.color_btn.setToolTip("글자색 바꾸기 (흰색/검은색)")
        self.color_btn.clicked.connect(self._on_text_color)
        self.top.addWidget(self.color_btn)

        # 아이콘 버튼들: 컬러 이모지 대신 Windows 기본 아이콘 글꼴(Segoe MDL2 Assets)의 기호를 써서
        # 단색으로 보이고 글자색(흰/검)을 그대로 따라가게 한다
        self.pin_btn = self._icon_button("\uE718", "항상 위", self._on_topmost, PinButton)   # 핀
        # 눌린 상태 = 켜짐 (기울어진 핀, 반투명 배경과 얇은 테두리). 꺼졌을 때 마우스를 올려 생기는 배경과 헷갈리지 않게,
        # 이 버튼만 이름을 따로 줘서 올렸을 때의 배경을 없앤다
        self.pin_btn.setObjectName("pin")
        self.pin_btn.setCheckable(True)
        self.pin_btn.setChecked(self.vm.settings["topmost"])
        refresh_btn = self._icon_button("\uE72C", "지금 새로고침", self._on_refresh)  # 둥근 화살표
        close_btn = self._icon_button("\uE8BB", "종료", QApplication.quit)            # X
        self.buttons = [self.color_btn, self.pin_btn, refresh_btn, close_btn]
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.root.addLayout(self.top)

        # 한도 줄: 이름 | 막대 | 원형 게이지 | 퍼센트 | 남은 시간
        self.grid = QGridLayout()
        self.rows = []
        for i in range(2):
            name, bar, ring, pct, left = QLabel(), Bar(), Ring(), QLabel(), QLabel()
            pct.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            left.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)  # 남은 시간은 왼쪽 끝을 맞춰 두 줄이 세로로 나란히 시작하게
            left.setObjectName("dim")
            for col, w in enumerate((name, bar, ring, pct, left)):
                self.grid.addWidget(w, i, col)
            self.rows.append((name, bar, ring, pct, left))
        self.grid.setColumnStretch(4, 1)  # 맨 윗줄이 더 넓으면 남는 폭은 맨 끝(남은 시간) 칸이 가져가게
        self.root.addLayout(self.grid)

        # 상태 줄: 오류나 "불러오는 중"이 있을 때만 보인다
        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.hide()
        self.root.addWidget(self.status)
        self.title.setObjectName("dim")

    def _icon_button(self, glyph, tip, slot, kind=QPushButton):
        """맨 위 줄 오른쪽에 붙는 작은 아이콘 버튼 하나를 만든다. kind = 버튼 종류(클래스)."""
        b = kind(glyph)
        b.setObjectName("icon")
        b.setToolTip(tip)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda *_: slot())   # clicked가 넘기는 눌림 여부(bool)는 버린다
        self.top.addWidget(b)
        return b

    # ---------- 색/투명도/배율 ----------
    def _theme(self):
        """현재 글자색 설정에 맞는 색 묶음."""
        return THEMES[self.vm.settings["text_color"]]

    def _apply_style(self):
        """현재 글자색과 배율로 모든 위젯의 크기·간격·색을 다시 정한다."""
        s, t = self._s, self._theme()

        # 크기와 간격
        self.root.setContentsMargins(s(11), s(8), s(11), s(9))  # 바깥 여백 (왼, 위, 오른, 아래)
        self.root.setSpacing(s(2))
        self.top.setSpacing(s(4))
        self.grid.setHorizontalSpacing(s(5))
        self.grid.setVerticalSpacing(s(1))
        self.logo.setFixedSize(s(14), s(14))
        self.slider.setFixedSize(s(50), s(16))
        for b in self.buttons:
            b.setFixedSize(s(17), s(18))   # 버튼들이 한도 줄보다 넓어지지 않게 폭을 좁게
        for _, bar, ring, _, _ in self.rows:
            bar.setFixedSize(s(110), s(5))   # 막대 굵기 5: 얇은 가로 막대
            ring.setFixedSize(s(12), s(12))  # 막대 옆 작은 원형 게이지 (막대와 가운데 줄을 맞춤)

        # 색과 글자 크기 (px 단위로 줘야 배율대로 정확히 커진다)
        self.setStyleSheet(f"""
            QLabel {{ color: {t['text']}; font-family: 'Malgun Gothic'; font-size: {s(12)}px; }}
            QLabel#dim {{ color: {t['dim']}; font-size: {s(11)}px; }}
            QLabel#status {{ color: #ff5252; font-size: {s(11)}px; }}
            QPushButton {{ color: {t['text']}; background: transparent; border: none;
                          border-radius: {s(3)}px; font: bold {s(12)}px 'Segoe UI'; }}
            QPushButton#icon, QPushButton#pin {{ font: {s(10)}px 'Segoe MDL2 Assets'; }}
            QPushButton:hover {{ background: {t['hover']}; }}
            QPushButton#pin:hover {{ background: transparent; }}
            QPushButton#pin:checked {{ background: {t['on']}; border: 1px solid {t['groove']}; }}
            QSlider::groove:horizontal {{ height: {s(3)}px; background: {t['groove']};
                                         border-radius: {s(1)}px; }}
            QSlider::sub-page:horizontal, QSlider::add-page:horizontal {{ background: transparent; }}
            QSlider::handle:horizontal {{ width: {s(3)}px; margin: -{s(5)}px 0;
                                         border-radius: {s(1)}px; background: transparent; }}
            QSlider[hot="true"]::handle:horizontal {{ background: {HANDLE_BLUE}; }}
        """)
        self.update()

    def eventFilter(self, obj, e):
        """슬라이더에 마우스가 들어오면 파란 손잡이를 보이고, 나가면 숨긴다."""
        if obj is self.slider and e.type() in (QEvent.Enter, QEvent.Leave):
            self.slider.setProperty("hot", e.type() == QEvent.Enter)
            # 속성이 바뀐 것을 스타일시트에 다시 반영시킨다
            self.slider.style().unpolish(self.slider)
            self.slider.style().polish(self.slider)
        return super().eventFilter(obj, e)

    def paintEvent(self, _):
        """배경만 설정한 투명도로 칠하고, 오른쪽 아래에 크기 조절 손잡이 점을 그린다."""
        r, g, b = self._theme()["bg"]
        # 0으로 두면 Windows에서 마우스가 창을 통과해 끌 수 없으므로 최소 2를 남긴다
        alpha = max(2, int(self.vm.settings["alpha"] * 255))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(r, g, b, alpha))
        p.drawRoundedRect(self.rect(), self._s(6), self._s(6))

        # 손잡이: 모서리에 작은 점을 대각선으로 찍어 "여기를 끌면 된다"는 표시.
        # 평소엔 글자와 겹치지 않게 숨기고, 마우스가 창 위에 있을 때만 그린다.
        if not self.underMouse():
            return
        p.setBrush(QColor(self._theme()["dim"]))
        d, w, h = self._s(2), self.width(), self.height()
        for i in range(3):
            for j in range(i + 1):
                x = w - self._s(4) - (i - j) * self._s(3.5)
                y = h - self._s(4) - j * self._s(3.5)
                p.drawEllipse(QPointF(x, y), d / 2, d / 2)

    def enterEvent(self, e):
        """마우스가 창에 들어오면 손잡이 점을 그리도록 다시 칠한다."""
        self.update()

    def leaveEvent(self, e):
        """마우스가 창을 나가면 손잡이 점을 지우도록 다시 칠한다."""
        self.update()

    def _in_grip(self, pos):
        """마우스가 오른쪽 아래 크기 조절 손잡이 영역 안에 있는지."""
        g = self._s(GRIP)
        return pos.x() >= self.width() - g and pos.y() >= self.height() - g

    def _on_alpha(self, value):
        """슬라이더를 움직이면 배경 투명도를 바로 바꾸고, 저장은 멈춘 뒤로 미룬다."""
        self.vm.set_alpha(value / 100, save=False)
        self.update()
        self._alpha_save.start()  # 이미 돌고 있으면 0.5초를 처음부터 다시 센다

    def _on_text_color(self):
        """글자색 버튼: 흰색 ↔ 검은색."""
        self.vm.toggle_text_color()
        self._apply_style()
        self._redraw()

    # ---------- 항상 위 ----------
    def _on_topmost(self):
        """📌 버튼: 항상 위 켜기/끄기."""
        self.pin_btn.setChecked(self.vm.toggle_topmost())
        self._apply_topmost()

    def _apply_topmost(self):
        """창의 실제 '항상 위' 상태를 핀 버튼(설정)과 같게 맞춘다. 버튼을 누를 때와 1초마다 부르므로,
        Windows나 다른 프로그램이 '항상 위'를 풀거나 창 순서만 아래로 내려도 곧 되돌아온다. 테스트처럼 진짜 Windows 창이 아니면 건너뛴다."""
        if QGuiApplication.platformName() == "windows":
            win_topmost.set_topmost(int(self.winId()), self.vm.settings["topmost"])

    # ---------- 새로고침 ----------
    def _on_refresh(self):
        """새로고침 버튼: 2분 간격을 건너뛰고 바로 서버에 묻는다 (1분에 1번까지, ViewModel이 막아 줌)."""
        self.vm.refresh_async(force=True)

    # ---------- 이동 / 크기 조절 ----------
    def mousePressEvent(self, e):
        """왼쪽 버튼: 모서리면 크기 조절 시작, 아니면 창 이동 시작."""
        if e.button() != Qt.LeftButton:
            return
        gpos = e.globalPosition().toPoint()
        if self._in_grip(e.position().toPoint()):
            self._resize_start = (gpos.x(), self.vm.settings["scale"], self.width())
        else:
            self._drag_offset = gpos - self.pos()

    def mouseMoveEvent(self, e):
        """누른 채 움직이면 이동/크기 조절, 그냥 움직이면 모서리에서 커서 모양만 바꾼다."""
        gpos = e.globalPosition().toPoint()
        if self._resize_start:
            # 창 폭이 늘어난 비율만큼 배율을 키운다 (가로세로 비율은 유지)
            x0, scale0, w0 = self._resize_start
            self.vm.set_scale(scale0 * (w0 + gpos.x() - x0) / w0, save=False)
            self._apply_style()
        elif self._drag_offset is not None:
            self.move(gpos - self._drag_offset)
        elif self._in_grip(e.position().toPoint()):
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, e):
        """놓으면 위치나 배율을 저장한다."""
        if self._resize_start:
            self._resize_start = None
            self.vm.set_scale(self.vm.settings["scale"])  # 저장
        elif self._drag_offset is not None:
            self._drag_offset = None
            self.vm.save_position(self.x(), self.y())

    def contextMenuEvent(self, e):
        """우클릭 메뉴: 새로고침 / 종료."""
        menu = QMenu(self)
        # 메뉴로 누르면 2분 간격을 건너뛰고 바로 서버에 묻는다 (1분에 1번까지)
        refresh = QAction("지금 새로고침", menu, triggered=lambda *_: self._on_refresh())
        quit_ = QAction("종료", menu, triggered=QApplication.quit)
        menu.addActions([refresh, quit_])
        menu.exec(e.globalPos())

    def closeEvent(self, _):
        """Alt+F4 등으로 창이 닫히면 프로그램도 함께 끝낸다.
        이 창은 작업 표시줄에 없는 Tool 창이라, 창만 닫으면 프로그램이 숨은 채로 계속 서버에 묻는다.
        그러면 요청 제한에 걸리기 쉽고, 하나만 켜지게 막아 둔 탓에 새로 켤 수도 없다."""
        QApplication.quit()

    # ---------- 주기 작업 ----------
    def _start_timers(self):
        """10초마다 사용량 갱신(캐시 우선), 1초마다 화면 갱신과 '항상 위' 확인 타이머를 켠다."""
        self.vm.refresh_async()
        self._poll_timer = QTimer(self, interval=REFRESH_MS, timeout=self.vm.refresh_async)
        self._poll_timer.start()
        self._draw_timer = QTimer(self, interval=REDRAW_MS, timeout=self._redraw)
        self._draw_timer.timeout.connect(self._apply_topmost)
        self._draw_timer.start()

    def _redraw(self):
        """ViewModel 값을 화면에 다시 그린다 (새로 읽은 값 반영 + 남은 시간 갱신)."""
        track = self._theme()["track"]
        for (name, bar, ring, pct, left), row in zip(self.rows, self.vm.rows()):
            label, percent, color, remaining = row
            name.setText(label)
            # 퍼센트가 None(하루 넘게 지난 값)이면 게이지는 비우고 숫자 자리에 '?'를 쓴다
            bar.set_value(percent or 0, color, track)
            ring.set_value(percent or 0, color, track)
            pct.setText("?" if percent is None else f"{percent:.0f}%")
            left.setText(remaining)
        text = self.vm.status()
        self.status.setText(text)
        self.status.setVisible(bool(text))
