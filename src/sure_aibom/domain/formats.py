"""sure-aibom 이 만드는 BOM 의 형식과 spec 에 대한 정의.

    SPEC_BY_FORMAT   형식마다 쓸 수 있는 spec 과, spec 마다의 이름, 규제 필드 형태, 스키마 파일
    FORMATS, SPECS   형식 목록, spec 목록
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Spec:
    """spec 하나에 대한 정의."""
    name: str      # 화면에 찍는 이름 (CycloneDX 1.7, AI-BOM v0.6 (SPDX))
    form: str      # 규제 필드 형태 (properties, typed)
    schema: str    # 스키마 파일 이름 (engine/common/schemas/ 안의 파일)


# 형식 → spec → Spec. 형식마다 첫 줄이 기본 spec 이다. v0.6 은 두 형식에 다 있다 (AI-BOM v0.6 의 CycloneDX 판과 SPDX 판)
SPEC_BY_FORMAT = {
    "cyclonedx": {"1.7":   Spec("CycloneDX 1.7",           "properties", "bom-1.7.schema.json"),
                  "v0.6":  Spec("AI-BOM v0.6 (CycloneDX)", "typed",      "aibom-v0.6-cyclonedx.schema.json")},
    "spdx":      {"3.0.1": Spec("SPDX 3.0.1",              "typed",      "spdx-3.0.1.schema.json"),
                  "v0.6":  Spec("AI-BOM v0.6 (SPDX)",      "typed",      "aibom-v0.6-spdx.schema.json")},
}
FORMATS = tuple(SPEC_BY_FORMAT)                                                              # 형식 목록 (cyclonedx, spdx)
SPECS = tuple(dict.fromkeys(spec for specs in SPEC_BY_FORMAT.values() for spec in specs))    # spec 목록. 겹치는 것은 한 번만 (1.7, v0.6, 3.0.1)
