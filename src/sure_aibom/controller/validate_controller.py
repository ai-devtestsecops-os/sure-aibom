"""validate 명령 핸들러. BOM 파일의 경로와 spec 을 service/validate_service.py 에 넘기고, 그 종료 코드를 돌려준다."""
from __future__ import annotations

import argparse

from ..service import validate_service


def cmd_validate(args: argparse.Namespace) -> int:
    """service 에 BOM 파일의 검증을 맡기고, service 가 돌려준 종료 코드를 그대로 돌려준다. 결과 줄과 오류 줄은 service 가 찍는다."""
    # 서비스 호출: 이 한 번만 부른다. BOM 읽기, 형식 알아내기, spec 고르기, 스키마 검증, 결과 줄은 service 가 맡는다
    return validate_service.validate(args.bom, args.spec)
