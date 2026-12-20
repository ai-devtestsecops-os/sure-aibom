"""BOM 문서를 스키마로 검증한다.

    detect_format   문서의 형식 (cyclonedx, spdx)
    validate_doc    형식과 spec 이 고른 스키마 하나로 하는 검증

    형식        spec                                                                              스키마 초안
    cyclonedx   1.7 (공식 CycloneDX 1.7, properties 형) · v0.6 (aibom-v0.6 CycloneDX, typed 형)   draft-07
    spdx        3.0.1 (공식 SPDX 3.0.1) · v0.6 (aibom-v0.6 SPDX, aibom_* 속성)                    2020-12

스키마 파일은 engine/common/schemas/ 에 있고, 파일 이름은 domain/formats.py 의 표에서 읽는다. 다른 스키마를 자동으로 시도하지 않는다.
어긋난 곳은 스무 줄까지 화면에 찍는다."""
from __future__ import annotations

import json
from functools import lru_cache
from importlib.resources import files
from pathlib import Path

import jsonschema
from jsonschema.exceptions import best_match
from referencing import Registry, Resource

from ..domain.formats import SPEC_BY_FORMAT
from ..utils.exceptions import StopError
from ..utils.log import log

SCHEMA_DIR = Path(str(files("sure_aibom.engine.common") / "schemas"))   # 스키마 폴더 (패키지 안. 편집 설치·wheel 설치 어디서든 같은 위치)
# CycloneDX 스키마 둘이 $ref 로 가리키는 파일들
CDX_REFERENCED_SCHEMAS = ("cryptography-defs.schema.json", "jsf-0.82.schema.json", "spdx.schema.json")


def detect_format(doc: dict, path: str) -> str:
    """문서의 형식을 돌려준다. 어느 쪽도 아니면 StopError 다.
        bomFormat 이 있다             "cyclonedx"
        @context 나 @graph 가 있다    "spdx"
        path   문서를 읽은 파일의 경로 (오류 글에 적는다)"""
    if isinstance(doc, dict) and "bomFormat" in doc:
        return "cyclonedx"
    if isinstance(doc, dict) and ("@context" in doc or "@graph" in doc):
        return "spdx"
    raise StopError(f"not a CycloneDX or SPDX document (no bomFormat or @context): {path}")


def validate_doc(doc: dict, fmt: str, spec: str) -> bool:
    """문서를 형식과 spec 이 고른 스키마로 검증하고, 맞는지를 돌려준다. 어긋난 곳은 화면에 찍는다. 형식에 없는 spec 이면 ValueError 다."""
    return (_validate_cdx if fmt == "cyclonedx" else _validate_spdx)(doc, spec)


def _schema_for(fmt: str, spec: str) -> Path:
    """형식과 spec 에 맞는 스키마 파일의 경로를 돌려준다. 형식에 없는 spec 이면 ValueError 다."""
    row = SPEC_BY_FORMAT.get(fmt, {}).get(spec)
    if row is None:
        raise ValueError(f"{fmt} 의 spec 은 {tuple(SPEC_BY_FORMAT.get(fmt, {}))} 중 하나여야 한다: {spec!r}")
    return SCHEMA_DIR / row.schema


def _validate_cdx(doc: dict, spec: str) -> bool:
    """CycloneDX 문서를 spec 이 고른 스키마로 검증하고, 맞는지를 돌려준다. 어긋난 곳은 화면에 찍는다."""
    errors = _cdx_errors(doc, _schema_for("cyclonedx", spec))
    _report(errors)
    return not errors


def _validate_spdx(doc: dict, spec: str) -> bool:
    """SPDX 3.0.1 JSON-LD 문서를 spec 이 고른 스키마로 검증하고, 맞는지를 돌려준다. 어긋난 곳은 화면에 찍는다."""
    errors = _spdx_errors(doc, _schema_for("spdx", spec))
    _report(errors)
    return not errors


def _cdx_errors(doc: dict, schema_path: Path) -> list[str]:
    """CycloneDX 문서가 스키마에 어긋난 곳을 "경로: 이유" 목록으로 돌려준다. $ref 가 가리키는 스키마도 함께 읽어 둔다."""
    registry = Registry()
    for name in (*(row.schema for row in SPEC_BY_FORMAT["cyclonedx"].values()), *CDX_REFERENCED_SCHEMAS):
        schema = _load(SCHEMA_DIR / name)
        uri = schema.get("$id") or name
        registry = registry.with_resource(uri, Resource.from_contents(schema))
        registry = registry.with_resource(name, Resource.from_contents(schema))
    validator = jsonschema.Draft7Validator(_load(schema_path), registry=registry)
    errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
    return [f"{'/'.join(str(p) for p in e.path)}: {e.message}" for e in errors]


def _spdx_errors(doc: dict, schema_path: Path) -> list[str]:
    """SPDX 문서가 스키마에 어긋난 곳을 "경로: 이유" 목록으로 돌려준다.
    문서의 겉모양(@context, @graph)을 먼저 보고, 맞으면 @graph 항목마다 그 type 의 클래스 정의로 검사한다. 이유는 300 자까지다."""
    schema = _load(schema_path)
    head = jsonschema.Draft202012Validator({
        "type": "object", "required": ["@context", "@graph"],
        "properties": {"@context": schema["properties"]["@context"],
                       "@graph": {"type": "array", "items": {"type": "object", "required": ["type"]}}}})
    out = [f"{'/'.join(str(p) for p in e.path)}: {e.message}" for e in sorted(head.iter_errors(doc), key=lambda e: list(e.path))]
    if out:
        return out
    classes = {ref["$ref"].split("/")[-1] for ref in schema["$defs"]["AnyClass"]["anyOf"]}
    for i, item in enumerate(doc["@graph"]):
        cls = item.get("type")
        if cls not in classes:
            out.append(f"@graph/{i}: {cls!r} is not an SPDX class")
            continue
        for e in sorted(_class_validator(schema_path, cls).iter_errors(item), key=lambda e: list(e.path)):
            cause = best_match([e]) if e.context else e
            where = "/".join(["@graph", str(i), *(str(p) for p in cause.absolute_path)])
            message = cause.message if len(cause.message) <= 300 else cause.message[:300] + " …"
            out.append(f"{where}: {message}")
    return out


@lru_cache(maxsize=256)
def _class_validator(schema_path: Path, cls: str) -> jsonschema.Draft202012Validator:
    """@graph 항목 하나를 그 클래스 정의로만 검사하는 검사기를 돌려준다.
    스키마 원문은 항목마다 78개 클래스의 anyOf 를 다 대 보아 문서 하나에 수십 초가 걸린다. 항목의 type 이 곧 클래스라 그것만 대 보면 결과는 같고 훨씬 빠르다."""
    schema = _load(schema_path)
    wrapper = {"$schema": schema.get("$schema"), "$defs": schema["$defs"], "type": "object",
               "allOf": [{"$ref": f"#/$defs/{cls}"}], "unevaluatedProperties": False}
    return jsonschema.Draft202012Validator(wrapper)


@lru_cache(maxsize=8)
def _load(path: Path) -> dict:
    """스키마 파일을 읽어 돌려준다."""
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _report(messages: list[str]) -> None:
    """어긋난 곳을 스무 줄까지 화면에 찍는다. 더 있으면 남은 수를 한 줄로 찍는다."""
    for m in messages[:20]:
        log(f"[sure-aibom]   {m}")
    if len(messages) > 20:
        log(f"[sure-aibom]   ... and {len(messages) - 20} more")
