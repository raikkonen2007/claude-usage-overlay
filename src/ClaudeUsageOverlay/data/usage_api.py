"""
데이터 계층: Claude 계정의 요금제 사용량을 가져오는 파일. 두 가지 방법이 있다.

1) read_cached_usage: Claude Code가 직접 조회해서 ~/.claude.json에 저장해 둔 값을 읽는다.
   네트워크를 쓰지 않으므로 요청 제한(429)에 걸리지 않는다. 먼저 이걸 쓴다.
2) fetch_usage: Anthropic 서버에 직접 묻는다. 캐시가 오래됐을 때만 쓴다.
   Claude Code가 로그인할 때 저장해 둔 토큰(~/.claude/.credentials.json)을 그대로 빌려 쓴다.
   토큰을 직접 갱신하지는 않는다. 갱신하면 Claude Code 쪽 로그인이 풀릴 수 있기 때문이다 (갱신은 claude_code.py가 맡긴다).
"""
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

# shortcut: 비공식 엔드포인트·캐시 형식이라 Anthropic이 바꾸면 깨진다, 그때 이 파일만 고치면 된다.
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
CREDENTIALS_PATH = os.path.expanduser("~/.claude/.credentials.json")
CLAUDE_CONFIG_PATH = os.path.expanduser("~/.claude.json")

# 한도를 조금 넘겨 100%보다 큰 값이 올 수는 있지만, 이보다 크면 형식이 바뀌었거나 깨진 값으로 본다
MAX_PERCENT = 1000

# 마지막으로 읽은 캐시: (그때 파일의 표시, 읽은 결과). 파일이 그대로면 큰 파일을 다시 읽지 않으려고 기억한다
_last_cache = (None, None)


class NotLoggedInError(Exception):
    """로그인 정보가 아예 없을 때 쓰는 예외. 갱신할 토큰이 없으므로 사용자가 직접 로그인해야 한다."""


class TokenExpiredError(Exception):
    """토큰이 만료됐을 때 쓰는 예외. 괄호 안의 글은 에러 기록 파일에 자세한 이유로 남는다."""


class RateLimitedError(Exception):
    """너무 자주 물어봐서 서버가 잠시 막았을 때(429) 쓰는 예외.
    retry_after = 서버가 "이만큼 뒤에 다시 물어봐"라고 알려준 시간(초). 알려주지 않았으면 0."""

    def __init__(self, retry_after: int = 0):
        super().__init__("요청 제한")
        self.retry_after = retry_after


class FormatChangedError(ValueError):
    """응답에 있어야 할 항목이 없거나 값이 말이 안 될 때 쓰는 예외.
    형식이 바뀐 것을 0%로 잘못 보여주거나, 이상한 값 때문에 화면이 멈추지 않게 하기 위한 것이다."""


@dataclass
class Limit:
    """한도 하나(5시간 또는 주간)의 사용률과 초기화 시각."""
    percent: float                  # 0~100 사용률
    resets_at: Optional[datetime]   # 한도가 다시 0이 되는 시각 (시간대 포함). 아직 사용 전이면 None


@dataclass
class Usage:
    """화면에 보여줄 사용량 묶음."""
    five_hour: Limit
    seven_day: Limit


def _read_token() -> str:
    """credentials 파일에서 액세스 토큰을 꺼낸다. 매번 새로 읽어 Claude Code가 갱신한 토큰을 따라간다.
    이미 만료된 토큰은 보내 봐야 거절만 당하므로(밤새 켜 두면 2분마다 한 번씩), 서버에 묻지 않고 바로 알린다."""
    try:
        with open(CREDENTIALS_PATH, encoding="utf-8") as f:
            oauth = json.load(f)["claudeAiOauth"]
        token, expires_ms = oauth["accessToken"], oauth.get("expiresAt")
    except (OSError, KeyError, TypeError, ValueError) as e:
        raise NotLoggedInError("로그인 파일이 없거나 읽을 수 없음") from e
    # 만료 시각은 1970년부터 센 밀리초다. 적혀 있지 않으면 만료 여부는 서버의 판단에 맡긴다
    if expires_ms and expires_ms / 1000 <= time.time():
        raise TokenExpiredError("만료 시각이 지나 서버에 묻지 않음")
    return token


def _retry_after(headers) -> int:
    """429 응답에서 서버가 알려준 대기 시간(Retry-After, 초)을 꺼낸다.
    이 서버는 0으로 주거나 아예 안 줄 때도 있다. 없거나 숫자가 아니면 0."""
    value = headers.get("Retry-After", "")
    return int(value) if value.isdecimal() else 0


def _parse_limit(raw: Optional[dict]) -> Limit:
    """서버 응답의 한도 항목 하나를 Limit 객체로 바꾼다.
    한동안 안 써서 한도 창이 아직 시작되지 않았으면 항목이나 시각이 비어(null) 올 수 있어 0%로 본다."""
    if raw is None:
        return Limit(0.0, None)
    if "utilization" not in raw:
        raise FormatChangedError("utilization 항목이 없음")
    # 소수점이 있는 utilization_precise(예: 24.2)도 오지만, Claude 화면은 올림한 utilization(25)을 보여준다.
    # 반올림해서 쓰면 Claude보다 1% 낮게 보일 수 있어, 같은 값을 그대로 쓴다.
    percent = float(raw["utilization"] or 0)
    if not 0 <= percent <= MAX_PERCENT:   # 숫자가 아닌 값(NaN)도 이 비교를 통과하지 못해 여기서 걸린다
        raise FormatChangedError("utilization 값이 범위를 벗어남")
    resets_at = datetime.fromisoformat(raw["resets_at"]) if raw.get("resets_at") else None
    if resets_at and resets_at.tzinfo is None:   # 시간대가 없으면 지금 시각과 비교할 수 없다
        raise FormatChangedError("resets_at에 시간대가 없음")
    return Limit(percent, resets_at)


def fetch_usage() -> Usage:
    """서버에 사용량을 물어보고 Usage로 돌려준다. 로그인 정보가 없으면 NotLoggedInError, 401/403이면 TokenExpiredError를 던진다."""
    req = urllib.request.Request(
        USAGE_URL,
        headers={
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "usage-overlay",
        },
    )
    # 보통 헤더는 서버가 다른 주소로 넘길 때(redirect) 그 주소로도 따라간다.
    # 로그인 토큰은 Anthropic 서버에만 가야 하므로, 따라가지 않는 헤더로 넣는다.
    req.add_unredirected_header("Authorization", "Bearer " + _read_token())
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # 401/403 = 토큰 만료. 다른 오류는 그대로 올려 화면에 표시한다.
        if e.code in (401, 403):
            raise TokenExpiredError(f"서버가 거절함, HTTP {e.code}") from e
        if e.code == 429:
            raise RateLimitedError(_retry_after(e.headers)) from e
        raise
    return _parse_usage(data)


def _parse_usage(data: dict) -> Usage:
    """서버 응답(또는 같은 모양의 캐시)을 Usage로 바꾼다.
    값이 null인 것은 '아직 안 씀'이지만, 항목 자체가 없으면 형식이 바뀐 것이므로 오류로 알린다."""
    if "five_hour" not in data or "seven_day" not in data:
        raise FormatChangedError("five_hour 또는 seven_day 항목이 없음")
    return Usage(
        five_hour=_parse_limit(data["five_hour"]),
        seven_day=_parse_limit(data["seven_day"]),
    )


def read_cached_usage() -> Optional[Tuple[Usage, datetime]]:
    """Claude Code가 ~/.claude.json에 저장해 둔 사용량과 그 조회 시각을 읽는다.
    파일이 없거나, 항목이 없거나 비었거나, 값이 이상하거나, Claude Code가 쓰는 도중이라 깨져 있으면 None.
    None이면 ViewModel이 캐시를 건너뛰고 서버에 묻는다."""
    global _last_cache
    try:
        # 10초마다 불리는데 파일은 수백 KB라, 파일 번호·고친 시각·크기가 지난번과 같으면 지난 결과를 그대로 쓴다
        info = os.stat(CLAUDE_CONFIG_PATH)
        mark = (info.st_ino, info.st_mtime_ns, info.st_size)
        if mark == _last_cache[0]:
            return _last_cache[1]
        with open(CLAUDE_CONFIG_PATH, encoding="utf-8") as f:
            cached = json.load(f)["cachedUsageUtilization"]
        fetched_at = datetime.fromtimestamp(cached["fetchedAtMs"] / 1000, timezone.utc)
        # 조회 시각이 미래면 믿을 수 없다. 그대로 쓰면 그 시각이 될 때까지 최신 값으로 여겨 서버에 묻지 않게 된다
        if fetched_at > datetime.now(timezone.utc):
            return None
        _last_cache = mark, (_parse_usage(cached["utilization"]), fetched_at)   # 제대로 읽었을 때만 기억한다
        return _last_cache[1]
    except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError):  # OverflowError: 너무 큰 숫자
        return None
