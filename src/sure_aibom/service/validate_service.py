"""validate 의 흐름. 형식 알아내기 → spec 고르기 → 스키마 검증.

BOM 파일을 읽고 결과를 찍는 것은 controller/validate_controller.py 다.
스키마에 어긋난 곳은 engine/validation.py 가 log 로 찍는다.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..engine.validation import detect_format, schema_for, validate_doc
from ..utils.formats import SPEC_BY_FORMAT


@dataclass
class Validation:
    fmt: str | None        # cyclonedx · spdx. 문서에서 알아내지 못하면 None
    spec: str | None       # 검증에 쓴 spec (주지 않았으면 그 형식의 기본)
    valid: bool | None     # None 이면 검증하지 못했다 (형식을 모르거나 spec 이 그 형식의 것이 아니다)


def validate(doc: dict, spec: str | None) -> Validation:
    """문서를 스키마로 검증한다. 형식은 문서에서 알아내고(bomFormat 이 있으면 CycloneDX, @context 가 있으면 SPDX),
    spec 을 주지 않으면 CycloneDX 문서는 1.7, SPDX 문서는 3.0.1 로 본다."""
    # 형식 알아내기: 문서에서 읽는다. CycloneDX 도 SPDX 도 아니면 검증하지 않고 끝낸다 (valid=None)
    fmt = detect_format(doc)
    if fmt is None:
        return Validation(None, spec, None)

    # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 맞는 스키마가 없어 검증하지 않고 끝낸다 (valid=None)
    spec = spec or SPEC_BY_FORMAT[fmt][0]
    if schema_for(fmt, spec) is None:
        return Validation(fmt, spec, None)

    # 스키마 검증: 어긋난 곳은 engine/validation.py 가 찍고, 여기서는 맞았는지만 돌려준다
    return Validation(fmt, spec, validate_doc(doc, fmt, spec))
