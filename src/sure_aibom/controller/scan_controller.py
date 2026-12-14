"""scan 명령 핸들러. 받은 옵션을 service/scan_service.py 에 넘기고, 돌려받은 결과를 줄로 찍고 종료 코드로 돌려준다."""
from __future__ import annotations

import argparse

from ..service import scan_service
from ..utils.log import set_verbose
from .respond import respond


def cmd_scan(args: argparse.Namespace) -> int:
    """service 에 스캔을 맡기고, service 가 돌려준 결과를 요약 줄과 오류 줄로 찍고 종료 코드로 돌려준다.
    입력 확인과 진행 중에 찍는 줄(시작 줄, 단계 줄, 경고 줄)은 service 가 맡는다."""
    set_verbose(getattr(args, "verbose", False))                   # -v: 모듈의 항목별 로그(건너뛴 것, 버린 값, 빈 필드)도 찍는다

    # 서비스 호출: 이 한 번만 부른다. scan 이 BOM 을 만들어 -o 로 준 경로에 쓰고 (주지 않았으면 표준출력), 어떻게 끝났는지를 돌려준다.
    # spec 고르기, 경로의 ~ 펼치기, 입력 확인(--format 과 --spec 의 조합, 경로, --data, 허브 리비전)과 단계 줄도 service 가 맡는다
    return respond(scan_service.scan(args.target, args.data, args.format, args.spec, args.output))
