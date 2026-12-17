"""
ViewModel: 화면(View)과 데이터(usage_api, settings_store) 사이의 중간 다리.

- 사용량을 백그라운드 스레드로 가져와 화면이 멈추지 않게 한다.
- 화면에 그대로 찍을 수 있는 글자/색/퍼센트로 바꿔 준다.
- 창 위치와 '항상 위' 상태를 저장한다.
화면 코드는 Qt만 알고, 이 파일은 Qt를 모른다.
"""
import threading
import urllib.error
from datetime import datetime, timedelta, timezone

from data import settings_store
from data import usage_api

# 막대 색 기준: 70% 미만 초록, 90% 미만 노랑, 그 이상 빨강.
GREEN, YELLOW, RED = "#4caf50", "#ffc107", "#f44336"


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
        self._usage = None      # 마지막으로 성공한 사용량
        self._error = None      # 마지막 오류 문구 (성공하면 None)
        self._retry_at = None   # 요청 제한(429)에 걸렸을 때 다시 물어봐도 되는 시각
        self._backoff_min = 0   # 지금 기다리는 분 수 (걸릴 때마다 5→10→20→30분)
        self._busy = False      # 조회가 진행 중인지 (같은 요청이 동시에 여러 번 나가는 것 방지)
        self._lock = threading.Lock()

    # ---------- 사용량 ----------
    def refresh_async(self) -> None:
        """사용량을 백그라운드에서 가져온다. 네트워크가 느려도 창이 굳지 않게 하려는 것.
        이미 조회 중이거나 요청 제한 대기 중이면 서버를 더 자극하지 않도록 아무것도 하지 않는다."""
        with self._lock:
            if self._busy or (self._retry_at and datetime.now(timezone.utc) < self._retry_at):
                return
            self._busy = True
        threading.Thread(target=self._refresh, daemon=True).start()

    def _refresh(self) -> None:
        """실제 조회. 결과나 오류를 잠금 안에서 저장한다 (스레드 간 충돌 방지)."""
        limited = False
        try:
            usage, error = usage_api.fetch_usage(), None
        except usage_api.TokenExpiredError:
            usage, error = None, "토큰 만료: Claude Code를 한 번 실행하세요"
        except usage_api.RateLimitedError:
            usage, error, limited = None, None, True
        except urllib.error.HTTPError as e:  # 서버 오류: 원인을 알 수 있게 상태 코드를 보여준다
            usage, error = None, f"조회 실패: HTTP {e.code}"
        except Exception as e:  # 네트워크 끊김 등: 앱이 죽지 않고 화면에 알린다
            usage, error = None, f"조회 실패: {type(e).__name__}"
        with self._lock:
            self._busy = False
            if limited:
                # 걸릴 때마다 대기 시간을 두 배로 (최대 30분)
                self._backoff_min = min(30, self._backoff_min * 2 or 5)
                self._retry_at = datetime.now(timezone.utc) + timedelta(minutes=self._backoff_min)
            else:
                self._backoff_min, self._retry_at = 0, None
            if usage:
                self._usage = usage
            self._error = error

    def rows(self) -> list:
        """화면에 그릴 줄 목록: (이름, 퍼센트, 색, 남은시간 글자). 아직 데이터가 없으면 빈 목록."""
        with self._lock:
            usage = self._usage
        if not usage:
            return []
        now = datetime.now(timezone.utc)
        return [
            (name, lim.percent, color_for(lim.percent), format_remaining(lim.resets_at, now))
            for name, lim in (("5시간", usage.five_hour), ("주간", usage.seven_day))
        ]

    def status(self) -> str:
        """오류가 있으면 오류 문구, 없으면 빈 글자. 요청 제한 중이면 남은 대기 시간을 보여준다."""
        with self._lock:
            if self._retry_at:
                left = format_remaining(self._retry_at, datetime.now(timezone.utc))
                return f"요청 제한: {left} 후 재시도"
            if self._error:
                return self._error
            return "" if self._usage else "불러오는 중..."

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
