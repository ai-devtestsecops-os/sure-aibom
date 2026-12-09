"""validate 의 흐름. BOM 파일 읽기 → 형식 알아내기 → spec 고르기 → 스키마 검증 → 결과 줄.

BOM 파일은 utils/json_file.py 의 read_json 으로 읽는다. 결과 줄과 오류 줄은 여기서 utils/log.py 의 log 로 찍고, 종료 코드를 돌려준다.
스키마에 어긋난 곳은 engine/validation.py 가 log 로 찍는다.
"""
from __future__ import annotations

from ..domain.exit_codes import EXIT_INVALID, EXIT_TOOL
from ..domain.formats import SPEC_BY_FORMAT, default_spec
from ..engine.validation import detect_format, validate_doc
from ..utils.json_file import read_json
from ..utils.log import log


def validate(path: str, spec: str | None) -> int:
    """BOM 파일을 읽어 스키마로 검증하고, 결과 한 줄을 찍고, 종료 코드를 돌려준다. 형식은 문서에서 알아내고(bomFormat 이 있으면 CycloneDX,
    @context 가 있으면 SPDX), spec 을 주지 않으면 CycloneDX 문서는 1.7, SPDX 문서는 3.0.1 로 본다.
    파일을 읽지 못하거나, CycloneDX 도 SPDX 도 아니거나, 준 spec 이 그 형식의 것이 아니면 그 이유를 오류 줄로 찍고 2 를 돌려준다.
    스키마에 어긋나면 3 을, 맞으면 0 을 돌려준다."""
    # BOM 읽기: 파일을 읽지 못하거나 JSON 이 아니면 그 이유를 찍고 끝낸다
    doc, error = read_json(path)
    if error is not None:
        log(f"[sure-aibom] error: {error}")
        return EXIT_TOOL

    # 형식 알아내기: 문서에서 읽는다. CycloneDX 도 SPDX 도 아니면 검증하지 않고 그 이유를 찍고 끝낸다
    fmt = detect_format(doc)
    if fmt is None:
        log(f"[sure-aibom] error: not a CycloneDX or SPDX document (no bomFormat or @context): {path}")
        return EXIT_TOOL

    # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 맞는 스키마가 없어 검증하지 않고 그 이유를 찍고 끝낸다
    spec = spec or default_spec(fmt)
    if spec not in SPEC_BY_FORMAT[fmt]:
        log(f"[sure-aibom] error: --spec {spec} is not a {fmt} spec, and {path} is a {fmt} document "
            f"(use {' or '.join(SPEC_BY_FORMAT[fmt])})")
        return EXIT_TOOL

    # 스키마 검증: 어긋난 곳은 engine/validation.py 가 찍고, 여기서는 맞았는지만 받는다
    valid = validate_doc(doc, fmt, spec)

    # 결과 로그: 스키마에 맞았는지 한 줄을 찍는다. 어긋났으면 종료 코드 3 으로 끝낸다
    name = f"{SPEC_BY_FORMAT[fmt][spec].name} schema"
    if not valid:
        log(f"[sure-aibom] Invalid against the {name} (--spec {spec}): {path}")
        return EXIT_INVALID
    log(f"[sure-aibom] Valid against the {name}: {path}")
    return 0
