"""로그 줄. controller, service, engine 이 같이 쓴다. 전부 표준에러로 찍어 표준출력의 BOM 과 섞이지 않는다.

    log      항상 찍는 줄 (시작과 끝, 단계 줄, 오류, 경고). controller, service, engine/common/stage.py, engine/validation.py 가 쓴다
    detail   -v 일 때만 찍는 줄 (모듈의 항목별 로그: 건너뛴 것, 버린 값, 빈 필드). engine 이 쓴다

-v 를 줬는지는 controller/scan_controller.py 가 service 를 부르기 전에 set_verbose 로 한 번 알려 준다.
"""
from __future__ import annotations

import sys

_verbose = False                                   # -v 를 줬는가. set_verbose 만 바꾼다


def set_verbose(on: bool) -> None:
    global _verbose
    _verbose = on


def log(msg: str) -> None:
    _write(msg)


def detail(msg: str) -> None:
    if _verbose:
        _write(msg)


def _write(msg: str) -> None:
    print(msg, file=sys.stderr)
