"""
ViewModel: 화면(View)과 데이터(usage_api, settings_store) 사이의 중간 다리.

- Claude Code가 저장해 둔 사용량을 읽어 온다 (서버에는 묻지 않음).
- 화면에 그대로 찍을 수 있는 글자/색/퍼센트로 바꿔 준다.
- 창 위치와 '항상 위' 상태를 저장한다.
화면 코드는 Qt만 알고, 이 파일은 Qt를 모른다.
"""
from datetime import datetime, timedelta, timezone

from data import settings_store
from data import usage_api

# 막대 색 기준: 70% 미만 초록, 90% 미만 노랑, 그 이상 빨강.
GREEN, YELLOW, RED = "#4caf50", "#ffc107", "#f44336"

# 사용량이 이 시간보다 오래됐으면 상태 줄에 'N분 전 기준'을 보여준다.
STALE_AFTER = timedelta(minutes=5)


def color_for(percent: float) -> str:
    """사용률에 맞는 막대 색을 고른다."""
    if percent >= 90:
        return RED
    if percent >= 70:
        return YELLOW
    return GREEN


def format_remaining(resets_at, now: datetime) -> str:
    """초기화까지 남은 시간을 '2일 3시간', '1시간 5분', '12분' 같은 짧은 글로 만든다.
    초기화 시각이 없으면(아직 한도 창이 시작 전) '-'를 돌려준다."""
    if resets_at is None:
        return "-"
    secs = max(0, int((resets_at - now).total_seconds()))
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    if days:
        return f"{days}일 {hours}시간"
    if hours:
        return f"{hours}시간 {mins}분"
    return f"{mins}분"


class OverlayViewModel:
    """오버레이 창 하나의 상태를 들고 있는 ViewModel."""

    def __init__(self):
        self.settings = settings_store.load()
        self._usage = None       # 마지막으로 읽은 사용량
        self._fetched_at = None  # Claude Code가 그 사용량을 서버에서 조회한 시각

    # ---------- 사용량 ----------
    def refresh(self) -> None:
        """Claude Code가 저장해 둔 사용량을 읽는다. 로컬 파일(약 200KB)이라 바로 끝나서 스레드가 필요 없다.
        파일이 잠깐 깨져 있으면(Claude Code가 쓰는 중) 마지막 값을 그대로 둔다."""
        cached = usage_api.read_cached_usage()
        if cached:
            self._usage, self._fetched_at = cached

    def rows(self) -> list:
        """화면에 그릴 줄 목록: (이름, 퍼센트, 색, 남은시간 글자). 아직 데이터가 없으면 빈 목록."""
        usage = self._usage
        if not usage:
            return []
        now = datetime.now(timezone.utc)
        rows = []
        for name, lim in (("5시간", usage.five_hour), ("주간", usage.seven_day)):
            # 초기화 시각이 이미 지났으면 그 한도는 0부터 다시 시작한 것이므로 옛 숫자 대신 0%로 보여준다
            if lim.resets_at is not None and lim.resets_at <= now:
                rows.append((name, 0.0, color_for(0), "-"))
            else:
                rows.append((name, lim.percent, color_for(lim.percent), format_remaining(lim.resets_at, now)))
        return rows

    def status(self) -> str:
        """상태 줄 글자. 데이터가 없으면 안내, 5분보다 오래됐으면 'N분 전 기준', 아니면 빈 글자."""
        if not self._usage:
            return "사용량 정보 없음: Claude Code를 실행하세요"
        now = datetime.now(timezone.utc)
        if now - self._fetched_at >= STALE_AFTER:
            return f"{format_remaining(now, self._fetched_at)} 전 기준"
        return ""

    # ---------- 설정 ----------
    def toggle_topmost(self) -> bool:
        """'항상 위'를 켜고 끈 뒤 새 상태를 돌려주고 저장한다."""
        self.settings["topmost"] = not self.settings["topmost"]
        settings_store.save(self.settings)
        return self.settings["topmost"]

    def set_alpha(self, alpha: float, save: bool = True) -> None:
        """배경 불투명도(0~1)를 정한다. 글자는 늘 보이므로 0(완전 투명)까지 허용한다.
        슬라이더를 움직이는 도중엔 save=False로 두고, 멈춘 뒤 한 번만 저장한다."""
        self.settings["alpha"] = min(1.0, max(0.0, alpha))
        if save:
            settings_store.save(self.settings)

    def toggle_text_color(self) -> None:
        """글자색을 흰색 ↔ 검은색으로 바꾸고 저장한다."""
        self.settings["text_color"] = "black" if self.settings["text_color"] == "white" else "white"
        settings_store.save(self.settings)

    def set_scale(self, scale: float, save: bool = True) -> None:
        """화면 배율(0.6~3.0배)을 정한다. 끄는 도중엔 save=False로 두고, 놓을 때만 저장한다."""
        self.settings["scale"] = min(3.0, max(0.6, scale))
        if save:
            settings_store.save(self.settings)

    def save_position(self, x: int, y: int) -> None:
        """창을 옮긴 뒤 위치를 저장한다."""
        self.settings["x"], self.settings["y"] = x, y
        settings_store.save(self.settings)
