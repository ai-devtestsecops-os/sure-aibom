"""쓸 spec 정하기.

    resolve_spec   쓸 spec 정하기
"""
from __future__ import annotations

from ..domain.formats import SPEC_BY_FORMAT
from ..utils.exceptions import StopError


def resolve_spec(fmt: str, spec: str | None, also: str = "") -> str:
    """쓸 spec 을 돌려준다. spec 이 None 이면 그 형식의 기본 spec 이다. 그 형식에 없는 spec 이면 StopError 다.
        also   StopError 의 글에 덧붙일 말 (예: ", and bom.json is a spdx document")"""
    spec = spec or next(iter(SPEC_BY_FORMAT[fmt]))
    if spec not in SPEC_BY_FORMAT[fmt]:
        raise StopError(f"{spec} is not a {fmt} spec{also} (use {' or '.join(SPEC_BY_FORMAT[fmt])})")
    return spec
