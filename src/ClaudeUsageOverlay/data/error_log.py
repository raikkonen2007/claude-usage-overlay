"""
에러 기록 파일: 사용량 조회가 실패할 때마다 시각과 이유를 텍스트 파일에 한 줄씩 남긴다.
화면의 상태 줄은 다음 조회에 성공하면 지워지므로, 언제 무슨 에러가 났는지 나중에 보려고 따로 적어 둔다.

파일 위치: %AppData%\\ClaudeUsageOverlay\\errors.log (설정 파일과 같은 폴더)
"""
import os
from datetime import datetime

from data.settings_store import SETTINGS_DIR

LOG_PATH = os.path.join(SETTINGS_DIR, "errors.log")

# 파일이 이 크기(약 200KB, 수천 줄)를 넘으면 errors.old.log로 이름을 바꾸고 새로 시작한다.
# 디스크를 계속 차지하지 않게 하면서, 바로 전 기록 한 묶음은 남겨 두려는 것이다.
MAX_BYTES = 200_000


def write(message: str) -> None:
    """'2026-12-24 16:40:05 요청 제한(429)'처럼 지금 시각과 함께 한 줄을 덧붙인다.
    기록에 실패해도(권한 없음, 디스크 가득 등) 오버레이는 계속 돌아가야 하므로 조용히 넘어간다."""
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n"
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)  # 처음 기록할 때 폴더가 없으면 만든다
        # 파일이 너무 커졌으면 옛 기록으로 옮기고 새 파일에 쓴다 (옛 기록이 이미 있으면 덮어쓴다)
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > MAX_BYTES:
            os.replace(LOG_PATH, LOG_PATH[:-len(".log")] + ".old.log")
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line)
    except OSError:
        pass
