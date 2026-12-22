"""
데이터 계층: Claude 계정의 요금제 사용량을 가져오는 파일. 두 가지 방법이 있다.

1) read_cached_usage: Claude Code가 직접 조회해서 ~/.claude.json에 저장해 둔 값을 읽는다.
   네트워크를 쓰지 않으므로 요청 제한(429)에 걸리지 않는다. 먼저 이걸 쓴다.
2) fetch_usage: Anthropic 서버에 직접 묻는다. 캐시가 오래됐을 때만 쓴다.
   Claude Code가 로그인할 때 저장해 둔 토큰(~/.claude/.credentials.json)을 그대로 빌려 쓴다.
   토큰을 직접 갱신하지는 않는다. 갱신하면 Claude Code 쪽 로그인이 풀릴 수 있기 때문이다.
"""
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

# shortcut: 비공식 엔드포인트·캐시 형식이라 Anthropic이 바꾸면 깨진다, 그때 이 파일만 고치면 된다.
USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
CREDENTIALS_PATH = os.path.expanduser("~/.claude/.credentials.json")
CLAUDE_CONFIG_PATH = os.path.expanduser("~/.claude.json")


class TokenExpiredError(Exception):
    """토큰이 없거나 만료되어 서버가 거절했을 때 쓰는 예외."""


class RateLimitedError(Exception):
    """너무 자주 물어봐서 서버가 잠시 막았을 때(429) 쓰는 예외."""


class FormatChangedError(ValueError):
    """응답에 있어야 할 항목이 없을 때 쓰는 예외. 형식이 바뀐 것을 0%로 잘못 보여주지 않기 위한 것이다."""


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
    """credentials 파일에서 액세스 토큰을 꺼낸다. 매번 새로 읽어 Claude Code가 갱신한 토큰을 따라간다."""
    try:
        with open(CREDENTIALS_PATH, encoding="utf-8") as f:
            return json.load(f)["claudeAiOauth"]["accessToken"]
    except (OSError, KeyError, ValueError) as e:
        raise TokenExpiredError("로그인 정보를 찾을 수 없음") from e


def _parse_limit(raw: Optional[dict]) -> Limit:
    """서버 응답의 한도 항목 하나를 Limit 객체로 바꾼다.
    한동안 안 써서 한도 창이 아직 시작되지 않았으면 항목이나 시각이 비어(null) 올 수 있어 0%로 본다."""
    if raw is None:
        return Limit(0.0, None)
    if "utilization" not in raw:
        raise FormatChangedError("utilization 항목이 없음")
    # 소수점이 있는 utilization_precise(예: 24.2)도 오지만, Claude 화면은 올림한 utilization(25)을 보여준다.
    # 반올림해서 쓰면 Claude보다 1% 낮게 보일 수 있어, 같은 값을 그대로 쓴다.
    percent = raw["utilization"] or 0
    resets_at = raw.get("resets_at")
    return Limit(float(percent), datetime.fromisoformat(resets_at) if resets_at else None)


def fetch_usage() -> Usage:
    """서버에 사용량을 물어보고 Usage로 돌려준다. 401/403이면 TokenExpiredError를 던진다."""
    req = urllib.request.Request(
        USAGE_URL,
        headers={
            "Authorization": "Bearer " + _read_token(),
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "usage-overlay",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # 401/403 = 토큰 만료. 다른 오류는 그대로 올려 화면에 표시한다.
        if e.code in (401, 403):
            raise TokenExpiredError("토큰 만료") from e
        if e.code == 429:
            raise RateLimitedError("요청 제한") from e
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
    파일이 없거나, 항목이 없거나 비었거나, Claude Code가 쓰는 도중이라 깨져 있으면 None."""
    try:
        with open(CLAUDE_CONFIG_PATH, encoding="utf-8") as f:
            cached = json.load(f)["cachedUsageUtilization"]
        fetched_at = datetime.fromtimestamp(cached["fetchedAtMs"] / 1000, timezone.utc)
        return _parse_usage(cached["utilization"]), fetched_at
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        return None
