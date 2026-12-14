"""sure-aibom 이 내보내는 형식과 spec. (형식, spec) 쌍마다 이름, 규제 필드 형태, 스키마 파일을 표 하나(SPEC_BY_FORMAT)에 적는다.
인자 선택지(cli.py), 기본 spec 과 spec 고르기(service), 규제 필드 형태(service), 스키마 파일(engine/validation.py),
SPDX 로 바꿀 수 있는 spec(engine/spdx.py)을 모두 이 표에서 읽는다."""
from __future__ import annotations

from dataclasses import dataclass

from ..utils.exceptions import StopError


@dataclass(frozen=True)
class Spec:
    name: str      # 로그에 찍는 이름
    form: str      # 규제 필드를 넣는 형태. engine/form.py 의 place_regulation_fields 에 넘긴다
    schema: str    # 검증할 스키마 파일. engine/common/schemas/ 안의 이름이다


# 쌍마다 한 줄이고, 형식마다 첫 줄이 기본 spec 이다. v0.6 은 두 형식에 다 있다 (AI-BOM v0.6 은 CycloneDX 판과 SPDX 판이 있다).
# 형태 properties 는 표준 properties 라 1.7·v0.6 스키마 모두에 맞고, typed 는 v0.6 스키마에만 맞는다.
# SPDX 는 typed 로 만든 뒤 바꾼다 — 3.0.1 이면 변환기가 v0.6 이 더한 값을 확장에 넣는다
SPEC_BY_FORMAT = {
    "cyclonedx": {"1.7":   Spec("CycloneDX 1.7",           "properties", "bom-1.7.schema.json"),
                  "v0.6":  Spec("AI-BOM v0.6 (CycloneDX)", "typed",      "aibom-v0.6-cyclonedx.schema.json")},
    "spdx":      {"3.0.1": Spec("SPDX 3.0.1",              "typed",      "spdx-3.0.1.schema.json"),
                  "v0.6":  Spec("AI-BOM v0.6 (SPDX)",      "typed",      "aibom-v0.6-spdx.schema.json")},
}
FORMATS = tuple(SPEC_BY_FORMAT)                                                              # --format 의 선택지 (scan)
SPECS = tuple(dict.fromkeys(spec for specs in SPEC_BY_FORMAT.values() for spec in specs))    # --spec 의 선택지 (scan · validate)


def default_spec(fmt: str) -> str:
    """--spec 을 주지 않았을 때 쓰는 spec. 표에서 그 형식의 첫 줄이다."""
    return next(iter(SPEC_BY_FORMAT[fmt]))


def pick_spec(fmt: str, spec: str | None, also: str = "") -> str:
    """쓸 spec 을 돌려준다. spec 을 주지 않았으면 그 형식의 기본 spec 을 고른다.
    준 spec 이 그 형식의 것이 아니면 StopError 다 (이유에 쓸 수 있는 spec 을 같이 적는다). also 는 그 이유에 덧붙일 말이다."""
    spec = spec or default_spec(fmt)
    if spec not in SPEC_BY_FORMAT[fmt]:
        raise StopError(f"--spec {spec} is not a {fmt} spec{also} (use {' or '.join(SPEC_BY_FORMAT[fmt])})")
    return spec
