"""scan 명령 핸들러. 받은 옵션을 service/scan_service.py 의 scan 에 넘기고, 돌려받은 결과(domain/result.py 의 Result)를 줄로 찍고 종료 코드로 돌려준다."""
from __future__ import annotations

import argparse

from ..service import scan_service
from ..utils.log import set_verbose
from ..utils.paths import expand_paths
from .respond import respond


def cmd_scan(args: argparse.Namespace) -> int:
    """옵션 값을 scan 에 넘기고, 돌려받은 Result 의 message 를 결과 줄로, errors 를 오류 줄로 찍고, status 를 종료 코드로 바꿔 돌려준다 (respond.py)."""
    set_verbose(getattr(args, "verbose", False))                   # -v: 모듈의 항목별 로그(건너뛴 것, 버린 값, 빈 필드)도 찍는다

    # 서비스 호출: 경로 옵션(대상, --data, -o)은 맨 앞의 ~ 를 펼쳐서 넘긴다
    return respond(scan_service.scan(expand_paths(args.target), expand_paths(args.data), args.format, args.spec, expand_paths(args.output)))
