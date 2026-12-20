"""쓸 spec 정하기.

    resolve_spec   쓸 spec 정하기
"""
from __future__ import annotations

from ..domain.formats import SPEC_BY_FORMAT
from ..utils.exceptions import StopError


def resolve_spec(fmt: str, spec: str | None, path: str | None = None) -> str:
    """쓸 spec 을 돌려준다. spec 이 None 이면 그 형식의 기본 spec 이다. 그 형식에 없는 spec 이면 StopError 다.
        path   fmt 을 알아낸 문서를 읽은 파일의 경로 (오류 글에 적는다). fmt 을 문서에서 알아낸 것이 아니면 None"""
    spec = spec or next(iter(SPEC_BY_FORMAT[fmt]))
    if spec not in SPEC_BY_FORMAT[fmt]:
        source = f", and {path} is a {fmt} document" if path is not None else ""   # 형식을 알아낸 문서를 알리는 말 (", and bom.json is a spdx document"). path 가 None 이면 빈 글
        raise StopError(f"{spec} is not a {fmt} spec{source} (use {' or '.join(SPEC_BY_FORMAT[fmt])})")
    return spec
