"""
시작 검사: exe 옆에 DLL 파일이 있으면 오버레이를 켜지 않고 안내 창만 띄운다.

Windows는 프로그램에 필요한 부품(DLL)을 찾을 때 Windows 폴더보다 exe가 있는 폴더를 먼저 본다.
그래서 다운로드 폴더처럼 아무 파일이나 섞이는 곳에서 켜면, 누가 넣어 둔 가짜 DLL이 오버레이와 함께 실행될 수 있다.
이 exe는 파일 하나로 끝나는 프로그램이라 옆에 DLL이 있을 이유가 없으므로, 하나라도 보이면 멈춘다.

main.pyw 안에서 검사하면 늦다. 그때는 이미 Qt가 DLL을 읽은 뒤다.
그래서 빌드할 때 PyInstaller의 --runtime-hook 옵션으로 넣어, Qt보다 먼저 실행되게 한다.
단, vcruntime140.dll과 vcruntime140_1.dll은 PyInstaller가 이 검사보다도 먼저 읽어서 여기서 막지 못한다.
README에서 새 폴더에 풀라고 안내하는 이유다.
"""
import ctypes
import glob
import os
import sys


def find_dlls(folder: str) -> list:
    """폴더 바로 안에 있는 DLL 파일 이름들을 돌려준다. 폴더 이름에 [ ]가 있어도 되도록 escape로 감싼다."""
    return sorted(os.path.basename(path) for path in glob.glob(os.path.join(glob.escape(folder), "*.dll")))


def stop_if_dlls_nearby() -> None:
    """exe 옆에 DLL이 있으면 이유와 해결 방법을 알려주고 프로그램을 끝낸다."""
    names = find_dlls(os.path.dirname(sys.executable))
    if not names:
        return
    # 안내 창을 띄울 때도 Windows가 DLL을 더 읽는다. 옆 폴더의 가짜를 읽지 않게 Windows 폴더에서만 찾도록 한다
    LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x800
    ctypes.windll.kernel32.SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)
    shown = "\n".join(names[:5]) + (f"\n외 {len(names) - 5}개" if len(names) > 5 else "")
    MB_ICONWARNING, MB_SETFOREGROUND = 0x30, 0x10000
    ctypes.windll.user32.MessageBoxW(
        None,
        "같은 폴더에 DLL 파일이 있어 오버레이를 켜지 않았습니다.\n"
        "가짜 DLL이 함께 실행되는 것을 막기 위해서입니다.\n\n"
        "새 폴더를 만들어 ClaudeUsageOverlay.exe만 옮긴 뒤 다시 실행하세요.\n\n"
        f"발견한 파일:\n{shown}",
        "ClaudeUsageOverlay", MB_ICONWARNING | MB_SETFOREGROUND)
    os._exit(1)  # 뒤에 남은 Qt 준비 단계로 넘어가지 않고 바로 끝낸다


# exe로 실행할 때만 검사한다. 소스로 실행하면 sys.executable이 Python 폴더라서 정상 DLL이 옆에 있다
if getattr(sys, "frozen", False):
    stop_if_dlls_nearby()
