"""
ViewModel의 계산 함수(색 고르기, 남은 시간 글자), Claude Code 캐시 읽기, 서버 조회 간격과 요청 제한 대기를
확인하는 간단한 자체 테스트.
실행: python src/ClaudeUsageOverlay/tests/test_viewmodel.py  → "OK"가 나오면 통과.
"""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

# 어디서 실행하든 프로그램 폴더(src/ClaudeUsageOverlay)의 data, ui 패키지를 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.viewmodel import GREEN, ORANGE, YELLOW, color_for, format_remaining

# 색 경계값 확인
assert color_for(0) == GREEN
assert color_for(49.4) == GREEN
assert color_for(49.6) == YELLOW      # 화면에 50%로 보이므로 색도 노랑
assert color_for(50) == YELLOW
assert color_for(79.4) == YELLOW
assert color_for(79.6) == ORANGE      # 화면에 80%로 보이므로 색도 주황
assert color_for(80) == ORANGE
assert color_for(100) == ORANGE

# 남은 시간 글자 확인
now = datetime(2026, 1, 1, tzinfo=timezone.utc)
assert format_remaining(now + timedelta(days=2, hours=3, minutes=5), now) == "\u20072d \u20073h"
assert format_remaining(now + timedelta(hours=1, minutes=5), now) == "\u20071h 05m"
assert format_remaining(now + timedelta(minutes=12), now) == "\u20070h 12m"
assert format_remaining(now + timedelta(hours=25, minutes=30), now) == "\u20071d \u20071h"
assert format_remaining(now + timedelta(days=6, hours=10, minutes=5), now) == "\u20076d 10h"  # 빈칸은 숫자 폭만큼
assert format_remaining(now + timedelta(hours=23, minutes=59), now) == "23h 59m"  # 1일 미만은 시·분
assert format_remaining(now + timedelta(minutes=59), now) == "\u20070h 59m"  # 1시간 미만도 0h를 붙인다
assert format_remaining(now + timedelta(minutes=61), now) == "\u20071h 01m"
assert format_remaining(now - timedelta(minutes=1), now) == "\u20070h 00m"  # 이미 지났으면 0분

from data import usage_api
from ui.viewmodel import OverlayViewModel

# 실제 ~/.claude.json과 같은 모양의 임시 파일로 캐시 읽기를 확인한다 (이 PC의 진짜 파일은 건드리지 않음)
tmp = os.path.join(tempfile.mkdtemp(), ".claude.json")
real_config_path, usage_api.CLAUDE_CONFIG_PATH = usage_api.CLAUDE_CONFIG_PATH, tmp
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
            "seven_day": {"utilization": 25, "utilization_precise": 24.2,
                          "resets_at": "2026-01-07T00:00:00+00:00"},
        }}}, f)
cached_usage, cached_at = usage_api.read_cached_usage()
assert cached_usage.five_hour.percent == 10 and cached_usage.seven_day.percent == 25  # Claude 화면과 같은 올림 값
assert cached_at == datetime(2026, 1, 1, tzinfo=timezone.utc)
with open(tmp, "w", encoding="utf-8") as f:
    json.dump({"cachedUsageUtilization": {"fetchedAtMs": 1, "utilization": None}}, f)
assert usage_api.read_cached_usage() is None                  # 사용량이 비어(null) 있어도 멈추지 않고 None
usage_api.CLAUDE_CONFIG_PATH = real_config_path

# 응답 형식이 바뀌면(항목 자체가 없으면) 0%로 보여주지 않고 오류를 낸다
for bad in ({}, {"five_hour": None}, {"five_hour": {"new_name": 5}, "seven_day": None}):
    try:
        usage_api._parse_usage(bad)
        assert False, bad
    except usage_api.FormatChangedError:
        pass

# 설정 파일이 json이지만 {...} 모양이 아니어도 기본값으로 켜진다
from data import settings_store

real_settings_path, settings_store.SETTINGS_PATH = settings_store.SETTINGS_PATH, tmp
with open(tmp, "w", encoding="utf-8") as f:
    f.write("null")
assert settings_store.load() == settings_store.DEFAULTS
settings_store.SETTINGS_PATH = real_settings_path

# 요청 제한(429) 대기: 서버 대신 가짜 함수를 끼워 넣어 확인한다 (실제 서버는 부르지 않음)


def _limited():
    raise usage_api.RateLimitedError()


# 테스트가 이 PC의 실제 Claude Code 캐시(~/.claude.json)에 휘둘리지 않게 캐시는 "없음"으로 둔다
usage_api.read_cached_usage = lambda: None
usage_api.fetch_usage = _limited
vm = OverlayViewModel()
vm._refresh()
assert vm._backoff_min == 1 and vm.status().startswith("요청 제한")
vm._refresh()
assert vm._backoff_min == 1               # 대기 중에는 서버에 다시 묻지 않는다
vm._retry_at = None                       # 대기 시간이 지났다고 치고
vm._refresh()
assert vm._backoff_min == 2               # 또 걸리면 두 배
vm._backoff_min, vm._retry_at = 16, None
vm._refresh()
assert vm._backoff_min == 30              # 최대 30분
vm._retry_at = None


def _fail():
    raise OSError()


usage_api.fetch_usage = _fail
vm._refresh()
assert vm._retry_at is None and vm.status() == "조회 실패: OSError"  # 다른 응답이 오면 대기 해제

# 서버 오류는 상태 코드까지 보여준다
import urllib.error


def _http503():
    raise urllib.error.HTTPError("u", 503, "x", {}, None)


usage_api.fetch_usage = _http503
vm._refresh()
assert vm.status() == "조회 실패: OSError"   # 오류 뒤 2분 동안은 자동으로 다시 묻지 않는다
vm._refresh(force=True)                      # 직접 누르면 바로 묻는다
assert vm.status() == "조회 실패: HTTP 503"

# 조회 중에 새로고침을 또 누르면 두 번째 요청은 보내지 않는다
import threading

gate, calls = threading.Event(), []


def _slow():
    calls.append(1)
    gate.wait(2)  # 첫 조회가 끝나지 않은 상태를 흉내
    raise OSError()


usage_api.fetch_usage = _slow
vm = OverlayViewModel()
vm.refresh_async()
vm.refresh_async()
vm.refresh_async()
gate.set()
for t in threading.enumerate():
    if t is not threading.current_thread() and t.daemon:
        t.join(3)
assert len(calls) == 1 and not vm._busy   # 요청은 1번만, 끝나면 다시 조회 가능
vm._fail_until = None                     # 오류 뒤 쉬는 시간이 지났다고 치고
vm.refresh_async()
for t in threading.enumerate():
    if t is not threading.current_thread() and t.daemon:
        t.join(3)
assert len(calls) == 2

# 서버가 한도 항목이나 초기화 시각을 비워(null) 보내도 0%, '-'로 보여준다
lim = usage_api._parse_limit(None)
assert lim.percent == 0.0 and lim.resets_at is None
lim = usage_api._parse_limit({"utilization": 0, "utilization_precise": None, "resets_at": None})
assert lim.percent == 0.0 and lim.resets_at is None
assert usage_api._parse_limit({"utilization": 12, "resets_at": "2026-01-01T00:00:00+00:00"}).percent == 12.0
assert format_remaining(None, now) == "-"

# Claude Code 캐시가 새것이면 서버에 묻지 않고 캐시만 쓴다
from data.usage_api import Limit, Usage

real_now = datetime.now(timezone.utc)
future = real_now + timedelta(hours=2)
fresh = Usage(Limit(42.0, future), Limit(7.0, future + timedelta(days=3)))
calls.clear()
usage_api.fetch_usage = lambda: calls.append(1)
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=1))
vm = OverlayViewModel()
vm._refresh()
assert calls == [] and vm.rows()[0][1] == 42.0 and vm.status() == ""

# 서버 조회 간격 2분: 1분 된 캐시는 서버에 묻지 않고, 3분 된 캐시면 묻는다
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=1))
vm = OverlayViewModel()
vm._refresh()
assert calls == []
usage_api.fetch_usage = lambda: (calls.append(1), fresh)[1]
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=3))
vm = OverlayViewModel()
vm._refresh()
assert calls == [1] and vm.status() == ""          # 서버에서 새로 받았으니 'N분 전' 안내 없음
vm._refresh()
assert calls == [1]                                 # 방금 받았으니 2분 동안은 다시 묻지 않는다

# "지금 새로고침"(force): 2분이 안 지났어도 바로 묻는다. 단 1분에 1번까지, 요청 제한 중엔 안 묻는다
vm._refresh(force=True)
assert calls == [1, 1]                              # 2분 간격을 건너뛰고 바로 조회
vm._refresh(force=True)
assert calls == [1, 1]                              # 1분 안에 또 누르면 무시하고
assert vm.status() == "새로고침은 1분에 1번만 가능"  # 이유를 잠깐 보여준다
vm._notice = None
vm._last_forced -= timedelta(minutes=2)             # 1분이 지났다고 치면
vm._refresh(force=True)
assert calls == [1, 1, 1]                           # 다시 조회
vm._last_forced = None
vm._retry_at = real_now + timedelta(minutes=5)      # 요청 제한 대기 중이면
vm._refresh(force=True)
assert calls == [1, 1, 1]                           # 직접 눌러도 묻지 않고
assert vm.status().startswith("요청 제한 중: ")     # 이유를 잠깐 보여준다
vm._notice = None
assert vm.status() == ""                            # 숫자가 최신이면 '요청 제한'은 띄우지 않는다

# 2분이 막 지나 다음 조회를 기다리는 몇 초 동안은 'N분 전' 안내가 깜빡이지 않는다
vm._fetched_at = datetime.now(timezone.utc) - timedelta(minutes=2, seconds=10)
vm._retry_at = None
assert vm.status() == ""

# 캐시가 2분보다 오래됐고 서버도 요청 제한이면: 숫자는 그대로 두고 'N분 전 기준 · 요청 제한'
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(minutes=12))
usage_api.fetch_usage = _limited
vm = OverlayViewModel()
vm._refresh()
assert vm.rows()[0][1] == 42.0
assert vm.status() == "\u20070h 12m 전 기준 · 요청 제한", vm.status()

# 하루 넘게 지난 값은 숫자 대신 None('?')으로, 하루가 안 됐으면 숫자를 그대로
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(days=1, minutes=1))
vm = OverlayViewModel(); vm._refresh()
assert vm.rows()[0][1] is None and vm.rows()[1][1] is None
usage_api.read_cached_usage = lambda: (fresh, real_now - timedelta(hours=23))
vm = OverlayViewModel(); vm._refresh()
assert vm.rows()[0][1] == 42.0

# 초기화 시각이 지난 한도는 옛 숫자 대신 0%, '-'
past = Usage(Limit(80.0, real_now - timedelta(minutes=1)), Limit(7.0, future))
usage_api.read_cached_usage = lambda: (past, real_now - timedelta(minutes=1))
vm = OverlayViewModel()
vm._refresh()
assert vm.rows()[0][1:] == (0.0, GREEN, "-") and vm.rows()[1][1] == 7.0

print("OK")
