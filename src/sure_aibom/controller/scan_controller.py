"""scan 명령 핸들러. 옵션 조합을 확인해 service/scan_service.py 에 값만 넘기고, 결과를 찍고, BOM 을 쓰고, 종료 코드를 돌려준다."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..service import scan_service
from ..utils.counts import groups, plural
from ..utils.exit_codes import EXIT_TOOL
from ..utils.formats import SPEC_BY_FORMAT, default_spec
from ..utils.log import log, set_verbose


def cmd_scan(args: argparse.Namespace) -> int:
    """옵션 조합을 확인하고, service 에 스캔을 맡긴 뒤, 받은 BOM 을 쓰고 요약 한 줄을 찍는다. 입력 확인과 단계 줄은 service 가 맡는다.
    syft·cdxgen 중 하나라도 실패하면 만든 만큼은 쓰되 종료 코드 2 로 끝낸다 (CI 가 모자란 BOM 을 성공으로 넘기지 않게)."""
    # 옵션 확인: 명령줄만 보면 아는 것(--format 과 --spec 의 조합)은 여기서 본다. 맞지 않으면 service 를 부르지 않고 끝낸다
    spec = args.spec or default_spec(args.format)
    if spec not in SPEC_BY_FORMAT[args.format]:
        log(f"[sure-aibom] error: --spec {spec} is not a {args.format} spec (use {' or '.join(SPEC_BY_FORMAT[args.format])})")
        return EXIT_TOOL

    # 서비스 호출: 이 한 번만 부른다. 실제로 있는지 봐야 하는 확인(경로, --data, 허브 리비전)과 단계 줄은 service 가 맡는다
    target = str(Path(args.target).expanduser()) if args.target.startswith("~") else args.target
    set_verbose(getattr(args, "verbose", False))                   # -v: 모듈의 항목별 로그(건너뛴 것, 버린 값, 빈 필드)도 찍는다
    result = scan_service.scan(target, args.data, args.format, spec)

    # 오류: BOM 을 만들지 못했으면(입력 오류, syft·cdxgen 둘 다 실패) service 가 돌려준 이유를 찍고, 아무것도 쓰지 않고 끝낸다
    for error in result.errors:
        log(f"[sure-aibom] error: {error}")
    if result.errors:
        return EXIT_TOOL

    # BOM 쓰기: -o 로 경로를 줬으면 파일로, 안 줬으면 표준출력으로
    text = json.dumps(result.doc, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)

    # 결과 로그: 요약 한 줄을 찍는다. 단계 줄들을 더하지 않고 다 만든 BOM 을 다시 센다 (병합·별칭 합치기로 줄어든 만큼이 여기 반영된다).
    # 실패한 단계가 있으면 BOM 은 썼어도 모자란 BOM 이라고 알리고 종료 코드 2 로 끝낸다
    bom = result.bom
    log(f"[sure-aibom] Wrote {args.output or 'stdout'} ({plural(len(bom['components']), 'component')}: "
        f"{groups(bom['components'])}; {plural(len(bom['dependencies']), 'dependency', 'dependencies')})")
    if result.failed:
        log(f"[sure-aibom] error: {' and '.join(result.failed)} failed, so the BOM is incomplete")
        return EXIT_TOOL
    return 0
