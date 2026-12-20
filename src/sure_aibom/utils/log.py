"""로그 줄 찍기. 모두 표준에러로 찍는다 (표준출력으로 내보내는 것과 섞이지 않는다).

    set_verbose   자세한 줄도 찍을지 정하기
    log           항상 찍는 줄
    detail        자세한 줄도 찍기로 했을 때만 찍는 줄
"""
from __future__ import annotations

import sys

_verbose = False                                   # 자세한 줄도 찍는가. set_verbose 만 바꾼다


def set_verbose(on: bool) -> None:
    """자세한 줄(detail)도 찍을지 정한다."""
    global _verbose
    _verbose = on


def log(msg: str) -> None:
    """줄 하나를 항상 찍는다."""
    _write(msg)


def detail(msg: str) -> None:
    """자세한 줄도 찍기로 했을 때만 줄 하나를 찍는다."""
    if _verbose:
        _write(msg)


def _write(msg: str) -> None:
    """줄 하나를 표준에러로 찍는다."""
    print(msg, file=sys.stderr)
