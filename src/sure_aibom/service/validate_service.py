"""validate 의 처리 흐름을 제어하고, 결과를 돌려준다 (domain/result.py 의 Result).

    validate    BOM 읽기 → 형식 알아내기 → spec 고르기 → 스키마 검증

처리를 중단해야 하는 오류는 StopError 다 (utils/exceptions.py). 발견한 곳에서 던지고, validate 에서만 받는다.
읽지 못한 파일, CycloneDX 도 SPDX 도 아닌 문서, 형식에 없는 spec 이 그 경우다.

돌려주는 Result:
    OK           문서가 스키마에 맞다. message 는 결과 글이다 (Valid against ...)
    INVALID      문서가 스키마에 어긋난다. message 는 결과 글이다 (Invalid against ...). 어긋난 곳은 engine/validation.py 가 찍는다
    ERROR        StopError 로 멈췄다. errors 는 그 이유다
    UNEXPECTED   예상하지 못한 예외가 났다. errors 는 그 종류와 글이고, trace 는 traceback 이다
"""
from __future__ import annotations

import traceback

from ..domain.formats import SPEC_BY_FORMAT
from ..domain.result import ERROR, INVALID, OK, UNEXPECTED, Result
from ..engine.spec import resolve_spec
from ..engine.validation import detect_format, validate_doc
from ..utils.exceptions import StopError
from ..utils.json_file import read_json


def validate(path: str, spec: str | None) -> Result:
    """BOM 파일을 스키마로 검증하고 Result 를 돌려준다. 형식은 문서에서 알아낸다 (bomFormat 이 있으면 CycloneDX, @context 가 있으면 SPDX).
        path   검증할 BOM 파일 경로
        spec   검증할 spec (CycloneDX 문서: 1.7, v0.6. SPDX 문서: 3.0.1, v0.6). None 이면 그 형식의 첫째"""
    try:
        # BOM 읽기: 파일을 읽지 못하거나 JSON 이 아니면 StopError 다
        doc = read_json(path)

        # 형식 알아내기: 문서에서 읽는다. CycloneDX 도 SPDX 도 아니면 StopError 다
        fmt = detect_format(doc, path)

        # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 StopError 다
        spec = resolve_spec(fmt, spec, also=f", and {path} is a {fmt} document")

        # 스키마 검증: 문서가 스키마에 맞는지 본다
        valid = validate_doc(doc, fmt, spec)

        # 결과: message 는 결과 글이다. 스키마에 어긋나면 INVALID 로 돌려준다
        name = f"{SPEC_BY_FORMAT[fmt][spec].name} schema"
        if not valid:
            return Result(INVALID, f"Invalid against the {name}: {path}")
        return Result(OK, f"Valid against the {name}: {path}")
    except StopError as e:
        # StopError: 그 이유를 errors 에 담아 ERROR 로 돌려준다
        return Result(ERROR, errors=e.reasons)
    except Exception as e:
        # 예상하지 못한 오류: 오류의 종류와 글을 errors 에, traceback 을 trace 에 담아 UNEXPECTED 로 돌려준다
        return Result(UNEXPECTED, errors=[f"unexpected error: {type(e).__name__}: {e}"], trace=traceback.format_exc())
