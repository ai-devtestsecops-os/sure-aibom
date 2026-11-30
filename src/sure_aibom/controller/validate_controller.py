"""validate 명령 핸들러. BOM 파일을 읽어 service/validate_service.py 에 넘기고, 결과를 찍고, 종료 코드를 돌려준다."""
from __future__ import annotations

import argparse
import json

from ..service import validate_service
from ..utils.exit_codes import EXIT_INVALID, EXIT_TOOL
from ..utils.formats import FORMAT_NAME, SPEC_BY_FORMAT
from ..utils.log import log


def cmd_validate(args: argparse.Namespace) -> int:
    """BOM 파일을 읽어 service 에 검증을 맡기고 결과 한 줄을 찍는다. 파일을 읽지 못하거나 검증할 수 없으면 종료 코드 2,
    스키마에 어긋나면 3 으로 끝낸다. 어긋난 곳은 engine/validation.py 가 찍는다."""
    # BOM 읽기: 파일을 읽지 못하거나 JSON 이 아니면 service 를 부르지 않고 끝낸다
    try:
        with open(args.bom, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        log(f"[sure-aibom] error: cannot read {args.bom} ({e})")
        return EXIT_TOOL

    # 서비스 호출: 이 한 번만 부른다. 형식 알아내기, spec 고르기, 스키마 검증은 service 가 맡는다
    result = validate_service.validate(doc, args.spec)

    # 오류: 검증하지 못했으면(CycloneDX 도 SPDX 도 아니거나, 준 spec 이 그 형식의 것이 아니면) 이유를 찍고 끝낸다
    if result.fmt is None:
        log(f"[sure-aibom] error: not a CycloneDX or SPDX document (no bomFormat or @context): {args.bom}")
        return EXIT_TOOL
    if result.valid is None:
        log(f"[sure-aibom] error: --spec {result.spec} is not a {result.fmt} spec, and {args.bom} is a {result.fmt} document "
            f"(use {' or '.join(SPEC_BY_FORMAT[result.fmt])})")
        return EXIT_TOOL

    # 결과 로그: 스키마에 맞았는지 한 줄을 찍는다. 어긋난 곳은 engine/validation.py 가 이미 찍었고, 어긋났으면 종료 코드 3 으로 끝낸다
    name = f"{FORMAT_NAME[(result.fmt, result.spec)]} schema"
    if not result.valid:
        log(f"[sure-aibom] Invalid against the {name} (--spec {result.spec}): {args.bom}")
        return EXIT_INVALID
    log(f"[sure-aibom] Valid against the {name}: {args.bom}")
    return 0
