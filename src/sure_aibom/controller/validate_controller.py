"""validate 명령 핸들러. BOM 파일의 경로(맨 앞의 ~ 를 펼친 것)와 spec 을 service/validate_service.py 에 넘기고, 돌려받은 결과를 줄로 찍고 종료 코드로 돌려준다."""
from __future__ import annotations

import argparse

from ..service import validate_service
from ..utils.paths import expand_paths
from .respond import respond


def cmd_validate(args: argparse.Namespace) -> int:
    """service 에 BOM 파일의 검증을 맡기고, service 가 돌려준 결과를 결과 줄과 오류 줄로 찍고 종료 코드로 돌려준다."""
    # 서비스 호출: 이 한 번만 부른다. BOM 파일의 경로는 맨 앞의 ~ 를 홈 폴더로 펼쳐서 넘긴다.
    # BOM 읽기, 형식 알아내기, spec 고르기, 스키마 검증은 service 가 맡는다
    return respond(validate_service.validate(expand_paths(args.bom), args.spec))
