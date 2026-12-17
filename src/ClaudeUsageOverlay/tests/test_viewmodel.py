"""
ViewModel의 계산 함수(색 고르기, 남은 시간 글자)와 Claude Code 캐시 읽기를 확인하는 간단한 자체 테스트.
실행: python src/ClaudeUsageOverlay/tests/test_viewmodel.py  → "OK"가 나오면 통과.
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

# 어디서 실행하든 프로그램 폴더(src/ClaudeUsageOverlay)의 data, ui 패키지를 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from data import usage_api
from data.usage_api import Limit, Usage
from ui.viewmodel import GREEN, RED, YELLOW, OverlayViewModel, color_for, format_remaining

# 색 경계값 확인
assert color_for(0) == GREEN
assert color_for(69.9) == GREEN
assert color_for(70) == YELLOW
assert color_for(89.9) == YELLOW
assert color_for(90) == RED
assert color_for(100) == RED

# 남은 시간 글자 확인
now = datetime(2026, 1, 1, tzinfo=timezone.utc)
assert format_remaining(now + timedelta(days=2, hours=3, minutes=5), now) == "2일 3시간"
assert format_remaining(now + timedelta(hours=1, minutes=5), now) == "1시간 5분"
assert format_remaining(now + timedelta(minutes=12), now) == "12분"
assert format_remaining(now - timedelta(minutes=1), now) == "0분"  # 이미 지났으면 0분
assert format_remaining(None, now) == "-"                          # 초기화 시각이 없으면 '-'

# 한도 항목이나 초기화 시각이 비어(null) 있어도 0%로 읽는다
lim = usage_api._parse_limit(None)
assert lim.percent == 0.0 and lim.resets_at is None
lim = usage_api._parse_limit({"utilization": 0, "utilization_precise": None, "resets_at": None})
assert lim.percent == 0.0 and lim.resets_at is None
assert usage_api._parse_limit({"utilization": 12, "resets_at": "2026-01-01T00:00:00+00:00"}).percent == 12.0

# 실제 ~/.claude.json과 같은 모양의 임시 파일로 캐시 읽기를 확인한다 (이 PC의 진짜 파일은 건드리지 않음)
tmp = os.path.join(tempfile.mkdtemp(), ".claude.json")
usage_api.CLAUDE_CONFIG_PATH = tmp
assert usage_api.read_cached_usage() is None                  # 파일이 없으면 None
with open(tmp, "w", encoding="utf-8") as f:
    f.write("{ 깨진 json")
assert usage_api.read_cached_usage() is None                  # Claude Code가 쓰는 도중이라 깨져 있어도 None
with open(tmp, "w", encoding="utf-8") as f:
    json.dump({"cachedUsageUtilization": {
        "fetchedAtMs": 1_767_225_600_000,                     # 2026-01-01 00:00 UTC
        "utilization": {
            "five_hour": {"utilization": 10, "utilization_precise": 9.6,
                          "resets_at": "2026-01-01T03:00:00+00:00"},
            "seven_day": {"utilization": 2, "utilization_precise": 1.3,
                          "resets_at": "2026-01-07T00:00:00+00:00"},
        }}}, f)
usage, fetched_at = usage_api.read_cached_usage()
assert usage.five_hour.percent == 9.6 and usage.seven_day.percent == 1.3
assert fetched_at == datetime(2026, 1, 1, tzinfo=timezone.utc)

# ViewModel: 캐시 함수를 가짜로 바꿔 상황별 표시를 확인한다
real_now = datetime.now(timezone.utc)
future = real_now + timedelta(hours=2)
fresh = Usage(Limit(42.0, future), Limit(7.0, future + timedelta(days=3)))

usage_api.read_cached_usage = lambda: None
vm = OverlayViewModel()
vm.refresh()
assert vm.rows() == [] and vm.status().startswith("사용량 정보 없음")   # 캐시가 없을 때

usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=1))
vm.refresh()
assert vm.rows()[0][1] == 42.0 and vm.status() == ""                   # 새 캐시: 안내 없음

usage_api.read_cached_usage = lambda: None
vm.refresh()
assert vm.rows()[0][1] == 42.0                                        # 잠깐 못 읽어도 마지막 값 유지

usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=12))
vm.refresh()
assert vm.status() == "12분 전 기준", vm.status()                       # 오래된 캐시: 몇 분 전 값인지 표시

# 초기화 시각이 지난 한도는 옛 숫자 대신 0%, '-'
past = Usage(Limit(80.0, real_now - timedelta(minutes=1)), Limit(7.0, future))
usage_api.read_cached_usage = lambda: (past, real_now - timedelta(minutes=1))
vm.refresh()
assert vm.rows()[0][1:] == (0.0, GREEN, "-") and vm.rows()[1][1] == 7.0

print("OK")
