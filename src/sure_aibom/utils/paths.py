"""파일 경로 다루기."""
from __future__ import annotations

import os


def expand_user(path: str | None) -> str | None:
    """경로 맨 앞의 ~ 를 홈 폴더로 펼친다. 셸이 펼치지 않은 채로도 온다 (따옴표 안, --output=~/x, 명령줄이 아닌 곳에서 부를 때).
    ~ 로 시작하지 않는 값과 모르는 사용자의 ~이름 은 그대로 돌려준다. 값이 없으면(None, 빈 글) 그대로 돌려준다."""
    return os.path.expanduser(path) if path else path
