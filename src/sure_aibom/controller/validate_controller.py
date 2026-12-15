"""validate 명령 핸들러. 받은 옵션을 service/validate_service.py 의 validate 에 넘기고, 돌려받은 결과(domain/result.py 의 Result)를 줄로 찍고 종료 코드로 돌려준다."""
from __future__ import annotations

import argparse

from ..service import validate_service
from ..utils.paths import expand_paths
from .respond import respond


def cmd_validate(args: argparse.Namespace) -> int:
    """옵션 값을 validate 에 넘기고, 돌려받은 Result 의 message 를 결과 줄로, errors 를 오류 줄로 찍고, status 를 종료 코드로 바꿔 돌려준다 (respond.py)."""
    # 서비스 호출: BOM 파일의 경로는 맨 앞의 ~ 를 펼쳐서 넘긴다
    return respond(validate_service.validate(expand_paths(args.bom), args.spec))
