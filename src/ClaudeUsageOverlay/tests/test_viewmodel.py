"""
ViewModel의 계산 함수(색 고르기, 남은 시간 글자), Claude Code 캐시와 설정 읽기, 서버 조회 간격과 요청 제한 대기를
확인하는 간단한 자체 테스트.
실행: python src/ClaudeUsageOverlay/tests/test_viewmodel.py  → "OK"가 나오면 통과.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

# 어디서 실행하든 프로그램 폴더(src/ClaudeUsageOverlay)의 data, ui 패키지를 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.viewmodel import GREEN, ORANGE, RED, YELLOW, color_for, format_remaining

# 색 경계값 확인
assert color_for(0) == GREEN
assert color_for(49.4) == GREEN
assert color_for(49.6) == YELLOW      # 화면에 50%로 보이므로 색도 노랑
assert color_for(50) == YELLOW
assert color_for(79.4) == YELLOW
assert color_for(79.6) == ORANGE      # 화면에 80%로 보이므로 색도 주황
assert color_for(80) == ORANGE
assert color_for(94.4) == ORANGE
assert color_for(94.6) == RED         # 화면에 95%로 보이므로 색도 빨강
assert color_for(95) == RED
assert color_for(100) == RED
assert color_for(120) == RED          # 한도를 넘긴 값이 와도 빨강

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

from data import claude_code, usage_api
from ui.viewmodel import OverlayViewModel

# 테스트 중에 이 PC의 진짜 Claude Code가 켜지지 않게, 갱신 함수는 가짜로 바꿔 둔다 (진짜 함수는 아래에서 따로 확인)
real_renew, claude_code.renew_login = claude_code.renew_login, lambda: "테스트 중"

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


def _cache(percent=5, resets_at="2027-01-01T00:00:00+00:00", fetched_ms=1_767_225_600_000):
    """값을 하나씩 바꿔 넣은 캐시 파일을 만들고, 읽은 결과를 돌려준다."""
    limit = {"utilization": percent, "resets_at": resets_at}
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"cachedUsageUtilization": {
            "fetchedAtMs": fetched_ms, "utilization": {"five_hour": limit, "seven_day": limit}}}, f)
    usage_api._last_cache = (None, None)   # 연달아 쓰면 고친 시각과 크기가 같을 수 있어, 늘 새로 읽게 한다
    return usage_api.read_cached_usage()


# 파일이 그대로면 다시 읽지 않고 지난 결과를 그대로 주고, 파일이 바뀌면 다시 읽는다
first = _cache()
assert first and usage_api.read_cached_usage() is first, "바뀌지 않은 파일을 다시 읽음"
with open(tmp, "a", encoding="utf-8") as f:
    f.write("\n")
again = usage_api.read_cached_usage()
assert again == first and again is not first, "바뀐 파일을 다시 읽지 않음"
os.remove(tmp)
assert usage_api.read_cached_usage() is None                  # 읽은 뒤에 파일이 없어지면 옛 값을 주지 않는다


# 값이 이상한 캐시는 버린다. 그대로 쓰면 화면이 빈칸이 되거나, 옛 숫자에서 멈춘 채 서버에도 묻지 않는다
assert _cache() is not None and _cache(percent=100) is not None   # 정상 값은 그대로 읽는다
for bad in ({"percent": float("nan")}, {"percent": 1e9}, {"percent": -1}, {"percent": 10**400},
            {"resets_at": "2027-01-01T00:00:00"},                 # 시간대가 없는 시각
            {"fetched_ms": 10**30}, {"fetched_ms": float("nan")},
            {"fetched_ms": time.time() * 1000 + 3_600_000}):      # 1시간 뒤에 조회했다는 캐시
    assert _cache(**bad) is None, bad
# 버린 뒤에는 멈추지 않고 서버에 물어서 채운다
real_fetch, usage_api.fetch_usage = usage_api.fetch_usage, lambda: usage_api.Usage(
    usage_api.Limit(7.0, None), usage_api.Limit(8.0, None))
vm = OverlayViewModel(); vm._refresh()
assert [row[1] for row in vm.rows()] == [7.0, 8.0]
usage_api.fetch_usage = real_fetch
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
# 정상 값은 그대로 읽고(양 끝 값 포함), 이상한 값은 그 항목만 기본값으로 바꾼다
good = {"x": -1500, "y": 0, "topmost": False, "alpha": 0, "text_color": "black", "scale": 3.0}
for bad in ({}, {"x": 10**12}, {"y": 1.5}, {"x": None}, {"topmost": "yes"}, {"alpha": 2}, {"alpha": True},
            {"text_color": "red"}, {"text_color": []}, {"scale": "big"}, {"scale": 1e6}, {"scale": float("nan")}):
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({**good, **bad}, f)
    assert settings_store.load() == {**good, **{key: settings_store.DEFAULTS[key] for key in bad}}, bad
settings_store.SETTINGS_PATH = real_settings_path

# 토큰 읽기: 만료 시각이 지났으면 서버에 묻지 않고 바로 알리고, 시각이 안 적혀 있으면 그대로 쓴다


def _write_token(**extra):
    """가짜 토큰이 든 로그인 파일을 임시 폴더에 만든다."""
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"claudeAiOauth": {"accessToken": "fake-token", **extra}}, f)


usage_api.CREDENTIALS_PATH = tmp
_write_token(expiresAt=time.time() * 1000 - 1)
try:
    usage_api._read_token()
    assert False, "만료된 토큰을 그대로 돌려줌"
except usage_api.TokenExpiredError:
    pass
with open(tmp, "w", encoding="utf-8") as f:
    f.write("{}")
try:
    usage_api._read_token()
    assert False, "로그인 정보가 없는데 오류가 안 남"
except usage_api.NotLoggedInError:
    pass
_write_token()
assert usage_api._read_token() == "fake-token"
_write_token(expiresAt=time.time() * 1000 + 3_600_000)
assert usage_api._read_token() == "fake-token"

# 실제 통신 확인: 이 PC 안에 가짜 서버를 띄우고 가짜 토큰으로 묻는다
got_tokens = []


class _FakeServer(http.server.BaseHTTPRequestHandler):
    """/limited는 요청 제한(429)을, /redirect는 다른 주소로 넘기는 것을 흉내 낸다."""

    def do_GET(self):
        got_tokens.append(self.headers.get("Authorization"))
        if self.path == "/limited":
            self.send_response(429)
            self.send_header("Retry-After", "471")
        elif self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/moved")
        else:
            self.send_response(401)
        self.end_headers()

    def log_message(self, *_):
        """요청마다 화면에 찍는 기본 기록을 끈다."""


server = http.server.HTTPServer(("127.0.0.1", 0), _FakeServer)
threading.Thread(target=server.serve_forever, daemon=True).start()
real_url = usage_api.USAGE_URL
usage_api.USAGE_URL = f"http://127.0.0.1:{server.server_port}/limited"
try:
    usage_api.fetch_usage()
    assert False, "429인데 오류가 안 남"
except usage_api.RateLimitedError as e:
    assert e.retry_after == 471                # 서버가 알려준 대기 시간을 읽는다
usage_api.USAGE_URL = f"http://127.0.0.1:{server.server_port}/redirect"
try:
    usage_api.fetch_usage()
    assert False, "401인데 오류가 안 남"
except usage_api.TokenExpiredError:
    pass
# 처음 물은 주소에는 토큰을 보내고, 넘겨진 주소에는 보내지 않는다
assert got_tokens == ["Bearer fake-token", "Bearer fake-token", None], got_tokens
server.shutdown()
server.server_close()
usage_api.USAGE_URL = real_url
assert usage_api._retry_after({}) == 0 and usage_api._retry_after({"Retry-After": "Wed, 21 Oct"}) == 0

# 요청 제한(429) 대기: 서버 대신 가짜 함수를 끼워 넣어 확인한다 (실제 서버는 부르지 않음)


def _limited(retry_after=0):
    raise usage_api.RateLimitedError(retry_after)


# 테스트가 이 PC의 실제 Claude Code 캐시(~/.claude.json)에 휘둘리지 않게 캐시는 "없음"으로 둔다
usage_api.read_cached_usage = lambda: None
# 에러 기록도 실제 파일 대신 임시 파일에 쓰게 한다 (테스트 실패가 진짜 기록에 섞이지 않게)
from data import error_log

error_log.LOG_PATH = os.path.join(tempfile.mkdtemp(), "errors.log")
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

# 서버가 대기 시간을 알려주면 그만큼 기다린다. 0이면 원래대로 1분, 이상하게 크면 1시간에서 자른다
for told, expected in ((471, 471), (0, 60), (10 ** 20, 3600)):
    usage_api.fetch_usage = lambda told=told: _limited(told)
    vm2 = OverlayViewModel()
    vm2._refresh()
    waiting = (vm2._retry_at - datetime.now(timezone.utc)).total_seconds()
    assert expected - 5 < waiting <= expected, (told, waiting)

# 막힌 뒤 1시간 동안은 5분 간격으로 묻고, 1시간이 지나면 다시 2분 간격으로 돌아온다
real_now = datetime.now(timezone.utc)
vm2 = OverlayViewModel()
vm2._usage = usage_api.Usage(usage_api.Limit(1.0, None), usage_api.Limit(1.0, None))
vm2._fetched_at, vm2._limited_at = real_now - timedelta(minutes=4), real_now
assert not vm2._needs_fetch() and vm2.status() == ""   # 4분 된 값: 아직 안 묻고, 안내도 깜빡이지 않는다
vm2._fetched_at = real_now - timedelta(minutes=6)
assert vm2._needs_fetch() and "전 기준" in vm2.status()
vm2._fetched_at, vm2._limited_at = real_now - timedelta(minutes=3), real_now - timedelta(minutes=61)
assert vm2._needs_fetch()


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

# 에러 기록: 같은 에러가 이어지면 한 번만, 풀리면 '정상으로 돌아옴'을 적고, 토큰은 절대 적지 않는다


def _bad_token():
    # 토큰에 줄바꿈이 섞이면 파이썬이 내는 예외. 글 속에 토큰이 통째로 들어 있다
    raise ValueError("Invalid header value b'Bearer fake-token\\n'")


error_log.LOG_PATH = os.path.join(tempfile.mkdtemp(), "errors.log")
vm2 = OverlayViewModel()
for answer in (_http503, _http503, _bad_token, lambda: _limited(471), lambda: None, lambda: None):
    usage_api.fetch_usage = answer
    vm2._fetch()
with open(error_log.LOG_PATH, encoding="utf-8") as f:
    log_lines = [line[20:] for line in f.read().splitlines()]   # 앞의 날짜·시각 20글자는 뺀다
assert log_lines == ["조회 실패: HTTP 503", "조회 실패: ValueError",
                     "요청 제한(429): 8분 뒤 다시 시도 (서버가 알려준 대기 471초)", "정상으로 돌아옴"], log_lines

# 토큰 만료: Claude Code에게 갱신을 맡기고, 되면 이어서 사용량을 보여준다
state = {"valid": False, "renew": "", "cache": None}   # 토큰이 유효한지, 갱신 함수의 답, 갱신 뒤의 캐시
renews, asks = [], []
real_usage = usage_api.Usage(usage_api.Limit(31.0, None), usage_api.Limit(32.0, None))


def _ask():
    asks.append(1)
    if not state["valid"]:
        raise usage_api.TokenExpiredError("만료")
    return real_usage


def _renew():
    renews.append(1)
    state["valid"] = state["renew"] == "" and state["cache"] != "그대로"
    return state["renew"]


usage_api.fetch_usage, claude_code.renew_login = _ask, _renew
vm2 = OverlayViewModel(); vm2._refresh()
assert vm2.rows()[0][1] == 31.0 and vm2.status() == "" and len(renews) == 1   # 캐시가 없으면 새 토큰으로 서버에 묻는다
state["valid"] = False; asks.clear()
cached_usage = usage_api.Usage(usage_api.Limit(41.0, None), usage_api.Limit(42.0, None))
usage_api.read_cached_usage = lambda: (cached_usage, datetime.now(timezone.utc)) if state["valid"] else None
vm2 = OverlayViewModel(); vm2._refresh()
assert vm2.rows()[0][1] == 41.0 and len(asks) == 1     # 갱신하며 새로 저장된 사용량이 있으면 서버에 또 묻지 않는다
usage_api.read_cached_usage = lambda: None

# 갱신이 안 되면: 안내를 보여주고, 10분 동안은 다시 켜지 않는다. 새로고침을 직접 누르면 바로 해 본다
for renew_answer, after, reason in (("Claude Code를 찾지 못함", None, "Claude Code를 찾지 못함"),
                                    ("", "그대로", "Claude Code를 켰지만 토큰이 그대로임")):
    state.update(valid=False, renew=renew_answer, cache=after); renews.clear()
    vm2 = OverlayViewModel(); vm2._refresh()
    assert vm2.status() == "토큰 만료: 터미널이나 VS Code의 Claude Code를 켜세요" and len(renews) == 1
    assert vm2._logged.endswith(f"(만료; 자동 갱신 안 됨: {reason})"), vm2._logged
    logged, vm2._fail_until = vm2._logged, None        # 오류 뒤 쉬는 2분이 지났다고 치고
    vm2._refresh()
    assert len(renews) == 1 and vm2._logged == logged  # 다시 켜지 않고, 같은 기록을 또 남기지도 않는다
    vm2._refresh(force=True)
    assert len(renews) == 2
    vm2._renewed_at -= timedelta(minutes=10); vm2._fail_until = None
    vm2._refresh()
    assert len(renews) == 3                            # 10분이 지나면 다시 해 본다


def _not_logged_in():
    raise usage_api.NotLoggedInError("없음")


usage_api.fetch_usage = _not_logged_in; renews.clear()
vm2 = OverlayViewModel(); vm2._refresh(force=True)
assert vm2.status().startswith("로그인 정보 없음") and renews == []   # 로그인 자체가 없으면 켜 봐야 소용없다

# 진짜 갱신 함수: Claude Code 대신 가짜 프로그램을 켜 본다
fake_home = tempfile.mkdtemp(prefix="[fake] ")         # 폴더 이름에 [ ]가 있어도 찾아야 한다
real_dir, settings_store.SETTINGS_DIR = settings_store.SETTINGS_DIR, os.path.join(fake_home, "work")
os.environ["FAKE_HOME"], claude_code.PLACES = fake_home, (("NO_SUCH_VARIABLE", "*"), ("FAKE_HOME", r"v*\claude.cmd"))
assert claude_code.find_claude() is None and real_renew() == "Claude Code를 찾지 못함"


def _fake_claude(version, body, age=0):
    """버전 폴더 안에 가짜 Claude Code(배치 파일)를 만든다. age초 전에 만든 것처럼 꾸민다."""
    path = os.path.join(fake_home, version, "claude.cmd")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("@echo off\n" + body)
    os.utime(path, (time.time() - age,) * 2)
    return path


_fake_claude("v1", "exit /b 9\n", age=100)
newest = _fake_claude("v2", 'echo %* > "%~dp0args.txt"\nset > "%~dp0env.txt"\nexit /b 0\n')
os.environ["CLAUDE_CODE_OAUTH_TOKEN"] = os.environ["ANTHROPIC_API_KEY"] = "fake"
assert claude_code.find_claude() == newest and real_renew() == ""
del os.environ["CLAUDE_CODE_OAUTH_TOKEN"], os.environ["ANTHROPIC_API_KEY"]
with open(os.path.join(fake_home, "v2", "args.txt")) as f:
    assert f.read().startswith("-p /usage ")
with open(os.path.join(fake_home, "v2", "env.txt"), errors="replace") as f:
    assert not [line for line in f if line.upper().startswith(("CLAUDE", "ANTHROPIC"))]   # 다른 로그인 정보는 넘기지 않는다
_fake_claude("v2", "exit /b 3\n")
assert real_renew() == "Claude Code 종료 코드 3"
# 오래 걸려도 강제로 끄지 않고, 그것이 끝나기 전에는 또 켜지 않는다
_fake_claude("v2", "ping -n 4 127.0.0.1 >nul\n")
claude_code.WAIT_SEC = 1
assert real_renew() == "Claude Code가 1초 안에 끝나지 않음"
assert claude_code._running.poll() is None and real_renew() == "앞서 켠 Claude Code가 아직 끝나지 않음"
assert claude_code._running.wait(10) == 0
settings_store.SETTINGS_DIR = real_dir
claude_code.renew_login = lambda: "테스트 중"

# 기록 파일이 너무 커지면 옛 파일로 옮기고 새로 시작한다
real_max, error_log.MAX_BYTES = error_log.MAX_BYTES, 0
error_log.write("새 기록")
with open(error_log.LOG_PATH, encoding="utf-8") as f:
    assert f.read().endswith("새 기록\n")
assert os.path.exists(error_log.LOG_PATH[:-len(".log")] + ".old.log")
error_log.MAX_BYTES = real_max

# 조회 중에 새로고침을 또 누르면 두 번째 요청은 보내지 않는다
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
