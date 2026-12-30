"""
ViewModel: 화면(View)과 데이터(usage_api, settings_store) 사이의 중간 다리.

- 사용량을 백그라운드 스레드로 가져와 화면이 멈추지 않게 한다.
- 화면에 그대로 찍을 수 있는 글자/색/퍼센트로 바꿔 준다.
- 창 위치와 '항상 위' 상태를 저장한다.
화면 코드는 Qt만 알고, 이 파일은 Qt를 모른다.
"""
import math
import threading
import urllib.error
from datetime import datetime, timedelta, timezone

from data import claude_code
from data import error_log
from data import settings_store
from data import usage_api

# 막대 색 기준: 50% 미만 초록, 50% 이상 노랑, 80% 이상 주황, 95% 이상 빨강(곧 막힌다는 뜻).
GREEN, YELLOW, ORANGE, RED = "#4caf50", "#ffc107", "#f57c00", "#e53935"

# 사용량이 이 시간보다 오래됐을 때만 서버에 직접 묻는다 (= 서버 요청은 최대 2분에 1번).
# 그 전에는 Claude Code가 저장해 둔 캐시만 읽어서 요청 제한(429)에 걸리지 않게 한다.
STALE_AFTER = timedelta(minutes=2)

# 요청 제한(429)에 걸리면 그 뒤 1시간 동안은 위 간격을 5분으로 늘린다.
# 풀리자마자 2분 간격으로 돌아가면, 같은 토큰을 쓰는 Claude Code의 요청과 합쳐져 곧 또 막히기 때문이다.
SLOW_FOR = timedelta(hours=1)
SLOW_STALE_AFTER = timedelta(minutes=5)
# 서버가 알려준 대기 시간(초)은 그대로 따르되, 이상하게 큰 값이 와도 1시간 뒤에는 한 번 다시 물어본다.
MAX_SERVER_WAIT_SEC = 3600

# 사용자가 "지금 새로고침"을 눌러 2분 간격을 건너뛰는 것은 1분에 1번까지만 허용한다 (연타로 막히지 않게).
MANUAL_GAP = timedelta(minutes=1)
# 토큰이 만료됐을 때 Claude Code를 켜서 갱신해 보는 간격. 갱신이 안 되는 상태일 때(인터넷 끊김, 로그인 풀림 등)
# 조회할 때마다 켜지 않게 한다. 새로고침을 직접 누르면 기다리지 않고 바로 해 본다.
RENEW_GAP = timedelta(minutes=10)

# 새로고침을 눌렀는데 조회하지 않았을 때, 그 이유를 상태 줄에 보여주는 시간
NOTICE_FOR = timedelta(seconds=4)

# 'N분 전 기준' 안내는 조회 간격보다 이만큼 더 지나야 띄운다. 조회는 10초마다 확인할 때 나가므로 간격보다 조금 늦는데,
# 여유를 안 두면 정상일 때도 조회 직전마다 안내가 깜빡인다.
NOTICE_MARGIN = timedelta(minutes=1)

# 이보다 오래된 사용량은 지금과 많이 다를 수 있어 숫자 대신 '?'로 보여준다
TOO_OLD = timedelta(days=1)


def color_for(percent: float) -> str:
    """사용률에 맞는 막대 색을 고른다. 화면 숫자와 색이 어긋나지 않게(49.6 → '50%' → 노랑) 반올림한 값으로 고른다."""
    percent = round(percent)
    if percent >= 95:
        return RED
    if percent >= 80:
        return ORANGE
    if percent >= 50:
        return YELLOW
    return GREEN


def format_remaining(resets_at, now: datetime) -> str:
    """초기화까지 남은 시간을 '6d 10h', ' 1h 05m', ' 0h 12m' 같은 짧은 글로 만든다.
    1일 이상 남았으면 날짜와 시간('1d 1h'), 그보다 적으면 1시간 미만이어도 '0h'를 붙인다.
    시간이 한 자리면 앞에 숫자 폭만큼의 빈칸(안 보이는 0)을 넣어 h·d 글자의 세로 줄을 맞춘다.
    초기화 시각이 없으면(아직 한도 창이 시작 전) '-'를 돌려준다."""
    if resets_at is None:
        return "-"
    total_min = max(0, int((resets_at - now).total_seconds())) // 60
    hours, mins = divmod(total_min, 60)
    if hours >= 24:                       # 하루 이상: 분은 빼고 날짜와 시간만 (주간 한도용)
        days, hours = divmod(hours, 24)
        # 한 자리 숫자 앞에는 숫자 폭만큼의 빈칸(FIGURE SPACE)을 넣는다.
        # 화면엔 안 보이지만 '04h 22m'과 ' 4d 11h'의 h·d 글자가 세로로 줄이 맞는다.
        return f"{days:\u2007>2}d {hours:\u2007>2}h"
    return f"{hours:\u2007>2}h {mins:02d}m"


class OverlayViewModel:
    """오버레이 창 하나의 상태를 들고 있는 ViewModel."""

    def __init__(self):
        self.settings = settings_store.load()
        self._usage = None      # 마지막으로 얻은 사용량 (캐시든 서버든)
        self._fetched_at = None # 그 사용량을 서버에서 조회한 시각
        self._error = None      # 마지막 오류 문구 (성공하면 None)
        self._retry_at = None   # 요청 제한(429)에 걸렸을 때 다시 물어봐도 되는 시각
        self._backoff_min = 0   # 지금 기다리는 분 수 (걸릴 때마다 1→2→4→8→16→30분)
        self._limited_at = None # 요청 제한(429)에 마지막으로 걸린 시각 (그 뒤 1시간은 천천히 묻는다)
        self._logged = None     # 기록 파일에 마지막으로 적은 에러 (같은 줄이 계속 쌓이는 것 방지)
        self._fail_until = None # 그 밖의 오류(토큰 만료, 인터넷 끊김 등) 뒤 자동 조회를 쉬는 시각
        self._renewed_at = None # 토큰 갱신을 마지막으로 해 본 시각
        self._renew_error = ""  # 그때 갱신되지 않은 이유 (기록 파일에 남긴다)
        self._notice = None     # 새로고침을 눌렀지만 조회하지 않은 이유: (글자, 사라질 시각)
        self._busy = False      # 조회가 진행 중인지 (같은 요청이 동시에 여러 번 나가는 것 방지)
        self._last_forced = None  # "지금 새로고침"으로 서버에 마지막으로 물은 시각
        self._lock = threading.Lock()

    # ---------- 사용량 ----------
    def refresh_async(self, force: bool = False) -> None:
        """사용량을 백그라운드에서 가져온다. 네트워크가 느려도 창이 굳지 않게 하려는 것.
        force=True는 "지금 새로고침" 메뉴용: 2분 간격을 건너뛰고 바로 서버에 묻는다.
        이미 조회 중이면 같은 일을 또 하지 않는다."""
        with self._lock:
            if self._busy:
                return
            self._busy = True
        threading.Thread(target=self._refresh, args=(force,), daemon=True).start()

    def _refresh(self, force: bool = False) -> None:
        """캐시를 먼저 읽고, 그래도 오래됐거나 사용자가 직접 요청했을 때만 서버에 묻는다. 끝나면 반드시 _busy를 푼다."""
        try:
            self._load_cache()
            if self._needs_fetch(force):
                self._fetch(force)
        finally:
            with self._lock:
                self._busy = False

    def _load_cache(self) -> None:
        """Claude Code가 저장해 둔 사용량이 지금 가진 것보다 새것이면 그걸로 바꾼다 (네트워크 안 씀)."""
        cached = usage_api.read_cached_usage()
        if not cached:
            return
        usage, fetched_at = cached
        with self._lock:
            if self._fetched_at is None or fetched_at > self._fetched_at:
                self._usage, self._fetched_at, self._error = usage, fetched_at, None

    def _fetch_gap(self, now: datetime) -> timedelta:
        """지금 쓸 서버 조회 간격. 평소엔 2분, 요청 제한에 걸린 지 1시간이 안 지났으면 5분. (잠금 안에서 부른다)"""
        if self._limited_at and now - self._limited_at < SLOW_FOR:
            return SLOW_STALE_AFTER
        return STALE_AFTER

    def _needs_fetch(self, force: bool = False) -> bool:
        """서버에 물어야 하는지 판단한다.
        - 요청 제한(429) 대기 중이면: 직접 요청이라도 묻지 않는다.
        - 다른 오류가 났으면: 2분 동안 자동으로는 다시 묻지 않는다 (직접 요청은 된다).
        - 직접 요청(force)이면: 마지막 직접 요청에서 1분이 지났을 때만 바로 묻는다.
        - 그 밖에는: 데이터가 조회 간격(평소 2분, 막힌 뒤 1시간은 5분)보다 오래됐을 때만 묻는다."""
        now = datetime.now(timezone.utc)
        with self._lock:
            if self._retry_at and now < self._retry_at:
                if force:
                    wait_min = int((self._retry_at - now).total_seconds()) // 60 + 1
                    self._notice = (f"요청 제한 중: {wait_min}분 후 가능", now + NOTICE_FOR)
                return False
            if force and (self._last_forced is None or now - self._last_forced >= MANUAL_GAP):
                self._last_forced = now
                return True
            if force:
                self._notice = ("새로고침은 1분에 1번만 가능", now + NOTICE_FOR)
            if self._fail_until and now < self._fail_until:
                return False
            return self._fetched_at is None or now - self._fetched_at >= self._fetch_gap(now)

    def _ask_usage(self, force: bool) -> usage_api.Usage:
        """서버에 사용량을 묻는다. 토큰이 만료됐으면 Claude Code에게 갱신을 맡기고 이어서 사용량을 얻는다."""
        try:
            return usage_api.fetch_usage()
        except usage_api.TokenExpiredError as e:
            expired = e
        now = datetime.now(timezone.utc)
        if force or self._renewed_at is None or now - self._renewed_at >= RENEW_GAP:
            self._renewed_at = now
            self._renew_error = claude_code.renew_login()
            if not self._renew_error:
                # 갱신하면서 Claude Code가 사용량도 새로 저장했으면 그 값을 쓴다. 바로 또 물으면 요청 제한에 걸리기 쉽다
                cached = usage_api.read_cached_usage()
                if cached and cached[1] >= now:
                    return cached[0]
                try:
                    return usage_api.fetch_usage()
                except usage_api.TokenExpiredError:
                    self._renew_error = "Claude Code를 켰지만 토큰이 그대로임"
        raise usage_api.TokenExpiredError(f"{expired}; 자동 갱신 안 됨: {self._renew_error}") from expired

    def _fetch(self, force: bool = False) -> None:
        """서버에 직접 조회. 결과나 오류를 잠금 안에서 저장한다 (스레드 간 충돌 방지)."""
        limited = None  # 요청 제한(429)에 걸렸으면 그 예외 (서버가 알려준 대기 시간이 들어 있다)
        detail = ""     # 화면엔 짧게 보여주고, 기록 파일에만 남길 자세한 원인
        try:
            usage, error = self._ask_usage(force), None
        except usage_api.NotLoggedInError as e:
            usage, error, detail = None, "로그인 정보 없음: 터미널이나 VS Code의 Claude Code에 로그인하세요", str(e)
        except usage_api.TokenExpiredError as e:
            usage, error, detail = None, "토큰 만료: 터미널이나 VS Code의 Claude Code를 켜세요", str(e)
        except usage_api.RateLimitedError as e:
            usage, error, limited = None, None, e
        except usage_api.FormatChangedError as e:
            usage, error, detail = None, "응답 형식이 바뀜: 새 버전을 확인하세요", str(e)
        except urllib.error.HTTPError as e:  # 서버 오류: 원인을 알 수 있게 상태 코드를 보여준다
            usage, error = None, f"조회 실패: HTTP {e.code}"
        except OSError as e:  # 네트워크 끊김 등. '연결 시간 초과' 같은 구체적인 이유는 기록 파일에 남긴다
            usage, error, detail = None, f"조회 실패: {type(e).__name__}", str(e)
        except Exception as e:  # 그 밖의 예외: 글 속에 로그인 토큰이 섞여 있을 수 있어 종류만 남긴다
            usage, error = None, f"조회 실패: {type(e).__name__}"
        now = datetime.now(timezone.utc)
        message = f"{error} ({detail})" if detail else error  # 기록 파일에 적을 글 (성공이면 None)
        with self._lock:
            if limited:
                # 걸릴 때마다 대기 시간을 두 배로 (최대 30분). 첫 대기는 1분: 시작할 때처럼 잠깐 막힌 경우 빨리 회복하려고
                self._backoff_min = min(30, self._backoff_min * 2 or 1)
                # 서버가 더 긴 대기 시간을 알려줬으면 그때까지 기다린다. 그 전에 물어도 거절만 당하기 때문이다
                wait = max(timedelta(minutes=self._backoff_min),
                           timedelta(seconds=min(limited.retry_after, MAX_SERVER_WAIT_SEC)))
                self._retry_at, self._limited_at = now + wait, now
                message = f"요청 제한(429): {math.ceil(wait / timedelta(minutes=1))}분 뒤 다시 시도"
                if limited.retry_after:
                    message += f" (서버가 알려준 대기 {limited.retry_after}초)"
            else:
                self._backoff_min, self._retry_at = 0, None
            if usage:
                self._usage, self._fetched_at = usage, now
            # 오류가 났을 때 10초마다 계속 묻지 않도록, 평소 조회 간격만큼 쉰다
            self._fail_until = now + STALE_AFTER if error else None
            self._error = error
        self._log_change(message)

    def _log_change(self, message) -> None:
        """조회 결과를 기록 파일에 남긴다. 화면 상태 줄은 다음 성공 때 지워져서, 나중에 원인을 볼 수 없기 때문이다.
        밤새 토큰이 만료된 때처럼 같은 에러가 이어지면 처음 한 번만 적고, 풀리면 '정상으로 돌아옴'을 적는다."""
        if message != self._logged:
            error_log.write(message or "정상으로 돌아옴")
            self._logged = message

    def rows(self) -> list:
        """화면에 그릴 줄 목록: (이름, 퍼센트, 색, 남은시간 글자). 아직 데이터가 없으면 빈 목록.
        퍼센트가 None이면 값이 하루 넘게 오래돼 믿을 수 없다는 뜻이다 (화면엔 '?')."""
        with self._lock:
            usage, fetched_at = self._usage, self._fetched_at
        if not usage:
            return []
        now = datetime.now(timezone.utc)
        too_old = now - fetched_at >= TOO_OLD
        rows = []
        for name, lim in (("5시간", usage.five_hour), ("주간", usage.seven_day)):
            # 초기화 시각이 이미 지났으면 그 한도는 0부터 다시 시작한 것이므로 옛 숫자 대신 0%로 보여준다
            if lim.resets_at is not None and lim.resets_at <= now:
                rows.append((name, None if too_old else 0.0, color_for(0), "-"))
            elif too_old:
                rows.append((name, None, color_for(0), format_remaining(lim.resets_at, now)))
            else:
                rows.append((name, lim.percent, color_for(lim.percent), format_remaining(lim.resets_at, now)))
        return rows

    def status(self) -> str:
        """상태 줄 글자. 데이터가 있으면 숫자는 계속 보여주고, 오래됐을 때만 ' 0h 12m 전 기준'처럼 이유를 덧붙인다."""
        now = datetime.now(timezone.utc)
        with self._lock:
            if self._notice and now < self._notice[1]:
                return self._notice[0]
            if not self._usage:
                if self._retry_at:
                    return f"요청 제한: {format_remaining(self._retry_at, now)} 후 재시도"
                return self._error or "불러오는 중..."
            parts = []
            if now - self._fetched_at >= self._fetch_gap(now) + NOTICE_MARGIN:
                parts.append(f"{format_remaining(now, self._fetched_at)} 전 기준")
                if self._retry_at:   # 숫자가 최신이면(캐시로 갱신됨) 요청 제한은 알릴 필요가 없다
                    parts.append("요청 제한")
            if self._error:
                parts.append(self._error)
            return " · ".join(parts)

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
