"""파일 경로 다루기."""
from __future__ import annotations

import os

ARCHIVE_SUFFIXES = (".tar", ".tar.gz", ".tgz")       # tar 묶음 파일의 이름 끝


def expand_paths(value: str | list[str] | None) -> str | list[str] | None:
    """경로 맨 앞의 ~ 를 홈 폴더로 펼친다. 명령줄로 받은 경로에 쓴다. 셸이 펼치지 않은 채로도 오기 때문이다 (따옴표 안, --output=~/x).
    value 는 경로 하나, 경로의 목록, 또는 없음(None, 빈 글)이다. 목록이면 하나씩 펼친 목록을, 없으면 그대로 돌려준다.
    ~ 로 시작하지 않는 값과 모르는 사용자의 ~이름 은 그대로 돌려준다."""
    if isinstance(value, list):
        return [expand_paths(item) for item in value]
    return os.path.expanduser(value) if value else value


def is_archive(path: str) -> bool:
    """이름이 tar 묶음 파일의 것인가 (.tar, .tar.gz, .tgz. 대소문자는 가리지 않는다). 이름만 보고, 파일이 있는지는 보지 않는다."""
    return path.lower().endswith(ARCHIVE_SUFFIXES)
