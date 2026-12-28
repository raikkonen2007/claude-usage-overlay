"""
시작 검사(startup_guard)가 exe 옆의 DLL을 찾아내는지 확인하는 간단한 자체 테스트.
실행: python src/ClaudeUsageOverlay/tests/test_startup_guard.py  → "OK"가 나오면 통과.
"""
import os
import sys
import tempfile

# 어디서 실행하든 프로그램 폴더(src/ClaudeUsageOverlay)의 파일을 찾을 수 있게 한다.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from startup_guard import find_dlls

with tempfile.TemporaryDirectory(prefix="[guard] ") as folder:  # 이름에 [ ]가 있는 폴더에서도 찾아야 한다
    # exe와 README, 이름에 dll이 들어갈 뿐인 파일만 있으면 정상
    for name in ("ClaudeUsageOverlay.exe", "README.md", "dll.txt"):
        open(os.path.join(folder, name), "w").close()
    assert find_dlls(folder) == []
    # DLL이 있으면 대문자 확장자여도 찾아낸다
    for name in ("version.dll", "DWMAPI.DLL"):
        open(os.path.join(folder, name), "w").close()
    assert find_dlls(folder) == ["DWMAPI.DLL", "version.dll"]

print("OK")
