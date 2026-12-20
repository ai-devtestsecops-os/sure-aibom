"""파일 경로 다루기.

    expand_paths   경로 맨 앞의 ~ 를 홈 폴더로 펼치기
    is_archive     tar 묶음 파일의 이름인가
"""
from __future__ import annotations

import os

ARCHIVE_SUFFIXES = (".tar", ".tar.gz", ".tgz")       # tar 묶음 파일의 이름 끝


def expand_paths(value: str | list[str] | None) -> str | list[str] | None:
    """경로 맨 앞의 ~ 를 홈 폴더로 펼쳐 돌려준다. ~ 로 시작하지 않는 경로와 모르는 사용자의 ~이름 은 그대로 돌려준다.
        경로 하나       펼친 경로
        경로의 목록     하나씩 펼친 목록
        None, 빈 글     그대로"""
    if isinstance(value, list):
        return [expand_paths(item) for item in value]
    return os.path.expanduser(value) if value else value


def is_archive(path: str) -> bool:
    """tar 묶음 파일의 이름인가 (.tar, .tar.gz, .tgz. 대소문자는 가리지 않는다). 이름만 보고, 파일이 있는지는 보지 않는다."""
    return path.lower().endswith(ARCHIVE_SUFFIXES)
