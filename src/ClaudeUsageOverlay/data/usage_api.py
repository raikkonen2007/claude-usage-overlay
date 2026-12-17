"""
데이터 계층: Claude 계정의 요금제 사용량을 읽어 오는 파일.

Claude Code는 사용량을 직접 조회해서 ~/.claude.json의 cachedUsageUtilization 항목에 저장해 둔다.
이 프로그램은 그 값을 읽기만 하고 서버에는 묻지 않는다.
서버에 직접 물으면 같은 토큰을 쓰는 Claude Code와 조회 한도를 나눠 쓰게 되어 둘 다 요청 제한(429)에 걸리기 때문이다.
"""
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Tuple

# shortcut: Claude Code 내부 캐시 형식이라 Claude Code가 바꾸면 깨진다, 그때 이 파일만 고치면 된다.
CLAUDE_CONFIG_PATH = os.path.expanduser("~/.claude.json")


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


def _parse_limit(raw: Optional[dict]) -> Limit:
    """한도 항목 하나를 Limit 객체로 바꾼다.
    한동안 안 써서 한도 창이 아직 시작되지 않았으면 항목이나 시각이 비어(null) 있을 수 있어 0%로 본다."""
    if not raw:
        return Limit(0.0, None)
    percent = raw.get("utilization_precise")
    if percent is None:
        percent = raw.get("utilization") or 0
    resets_at = raw.get("resets_at")
    return Limit(float(percent), datetime.fromisoformat(resets_at) if resets_at else None)


def _parse_usage(data: dict) -> Usage:
    """캐시에 저장된 사용량(서버 응답과 같은 모양)을 Usage로 바꾼다."""
    return Usage(
        five_hour=_parse_limit(data.get("five_hour")),
        seven_day=_parse_limit(data.get("seven_day")),
    )


def read_cached_usage() -> Optional[Tuple[Usage, datetime]]:
    """Claude Code가 ~/.claude.json에 저장해 둔 사용량과 그 조회 시각을 읽는다.
    파일이 없거나, 항목이 없거나, Claude Code가 쓰는 도중이라 깨져 있으면 None."""
    try:
        with open(CLAUDE_CONFIG_PATH, encoding="utf-8") as f:
            cached = json.load(f)["cachedUsageUtilization"]
        fetched_at = datetime.fromtimestamp(cached["fetchedAtMs"] / 1000, timezone.utc)
        return _parse_usage(cached["utilization"]), fetched_at
    except (OSError, KeyError, TypeError, ValueError):
        return None
