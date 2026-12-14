"""validate 의 흐름. 경로 펼치기 → BOM 파일 읽기 → 형식 알아내기 → spec 고르기 → 스키마 검증 → 결과.

BOM 파일은 utils/json_file.py 의 read_json 으로 읽는다. 어떻게 끝났는지는 결과(domain/result.py 의 Result)로 돌려주고, 줄로 찍는 것은 controller 가 한다.
파일을 읽지 못하거나 준 spec 이 그 형식의 것이 아니면 그것을 찾은 곳이 StopError 로 던지고 (utils/exceptions.py), validate 가 한 곳에서 받아 결과로 바꾼다.
스키마에 어긋난 곳은 engine/validation.py 가 log 로 찍는다.
"""
from __future__ import annotations

from ..domain.formats import SPEC_BY_FORMAT, pick_spec
from ..domain.result import ERROR, INVALID, OK, Result
from ..engine.validation import detect_format, validate_doc
from ..utils.exceptions import StopError
from ..utils.json_file import read_json
from ..utils.paths import expand_user


def validate(path: str, spec: str | None) -> Result:
    """BOM 파일을 읽어 스키마로 검증하고, 어떻게 끝났는지를 Result 로 돌려준다. 형식은 문서에서 알아내고(bomFormat 이 있으면 CycloneDX,
    @context 가 있으면 SPDX), spec 을 주지 않으면 CycloneDX 문서는 1.7, SPDX 문서는 3.0.1 로 본다.
    파일을 읽지 못하거나, CycloneDX 도 SPDX 도 아니거나, 준 spec 이 그 형식의 것이 아니면 그 이유를 errors 에 담아 ERROR 로 돌려준다.
    스키마에 어긋나면 INVALID 를, 맞으면 OK 를 돌려주고, 그 결과 글(Invalid·Valid against ...)을 message 에 담는다. path 는 맨 앞의 ~ 를 홈 폴더로 펼쳐서 쓴다."""
    try:
        # 경로 펼치기: path 맨 앞의 ~ 를 홈 폴더로 펼친다. 셸이 펼치지 않은 채로도 온다 (따옴표 안, 명령줄이 아닌 곳에서 부를 때)
        path = expand_user(path)

        # BOM 읽기: 파일을 읽지 못하거나 JSON 이 아니면 StopError 다
        doc = read_json(path)

        # 형식 알아내기: 문서에서 읽는다. CycloneDX 도 SPDX 도 아니면 검증하지 않고 그 이유를 돌려주고 끝낸다
        fmt = detect_format(doc)
        if fmt is None:
            return Result(ERROR, errors=[f"not a CycloneDX or SPDX document (no bomFormat or @context): {path}"])

        # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 맞는 스키마가 없어 StopError 다
        spec = pick_spec(fmt, spec, also=f", and {path} is a {fmt} document")

        # 스키마 검증: 어긋난 곳은 engine/validation.py 가 찍고, 여기서는 맞았는지만 받는다
        valid = validate_doc(doc, fmt, spec)
    except StopError as e:
        # 더 진행할 수 없는 문제: 문제를 찾은 곳이 던진 이유를 돌려주고 끝낸다
        return Result(ERROR, errors=e.reasons)

    # 결과: 스키마에 맞았는지를 글 한 줄과 같이 돌려준다
    name = f"{SPEC_BY_FORMAT[fmt][spec].name} schema"
    if not valid:
        return Result(INVALID, f"Invalid against the {name} (--spec {spec}): {path}")
    return Result(OK, f"Valid against the {name}: {path}")
