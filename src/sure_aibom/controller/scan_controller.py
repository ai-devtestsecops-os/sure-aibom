"""scan 명령 핸들러. 옵션 조합을 확인해 service/scan_service.py 에 값만 넘기고, 그 종료 코드를 돌려준다."""
from __future__ import annotations

import argparse
from pathlib import Path

from ..domain.exit_codes import EXIT_TOOL
from ..domain.formats import SPEC_BY_FORMAT, default_spec
from ..service import scan_service
from ..utils.log import log, set_verbose


def cmd_scan(args: argparse.Namespace) -> int:
    """옵션 조합을 확인하고, service 에 스캔을 맡기고, service 가 돌려준 종료 코드를 그대로 돌려준다.
    입력 확인과 찍는 줄(단계 줄, 요약 줄, 오류 줄)은 service 가 맡는다."""
    # 옵션 확인: 명령줄만 보면 아는 것(--format 과 --spec 의 조합)은 여기서 본다. 맞지 않으면 service 를 부르지 않고 끝낸다
    spec = args.spec or default_spec(args.format)
    if spec not in SPEC_BY_FORMAT[args.format]:
        log(f"[sure-aibom] error: --spec {spec} is not a {args.format} spec (use {' or '.join(SPEC_BY_FORMAT[args.format])})")
        return EXIT_TOOL

    # 서비스 호출: 이 한 번만 부른다. scan 이 BOM 을 만들어 -o 로 준 경로에 쓰고 (주지 않았으면 표준출력), 종료 코드를 돌려준다.
    # 실제로 있는지 봐야 하는 확인(경로, --data, 허브 리비전)과 단계 줄, 요약 줄, 오류 줄도 service 가 맡는다
    target = str(Path(args.target).expanduser()) if args.target.startswith("~") else args.target
    set_verbose(getattr(args, "verbose", False))                   # -v: 모듈의 항목별 로그(건너뛴 것, 버린 값, 빈 필드)도 찍는다
    return scan_service.scan(target, args.data, args.format, spec, args.output)
