"""모아 둔 값을 aibom-v0.6 규제 필드로 옮기고, 도구가 낸 properties 를 지운다.

    place_regulation_fields   규제 필드 채우기 (형태: properties, typed)
    drop_tool_properties      aibom:* 가 아닌 properties 지우기

모델 (type=machine-learning-model). 원본은 component.properties · modelCard.properties 의 도구 프로퍼티와 aibom-internal:model:* 다.

    v0.6 필드                 typed 형 (modelCard.…)                         properties 형 (modelCard.properties)
    hyperparameters           modelParameters.hyperparameters[]{name,value}  aibom:model:hyperparameters:<i>:name / :value
    parameterCount            modelParameters.parameterCount (integer)       aibom:model:parameterCount
    inputs maxSize            modelParameters.inputs[0].maxSize (string)     aibom:model:inputs:0:maxSize
    technicalRequirements     considerations.technicalRequirements[]         aibom:model:technicalRequirements:<i>

데이터셋 (type=data). 원본은 component.properties 의 aibom-internal:dataset:* 다.

    v0.6 필드                 typed 형 (data[0].…)                           properties 형 (component.properties)
    size                      size (integer)                                 aibom:dataset:size
    modality                  modality[] (enum)                              aibom:dataset:modality:<i>
    availability              contents.availability (enum)                   aibom:dataset:availability
    intendedUse               intendedUse (string)                           aibom:dataset:intendedUse
    collectionProcess         collectionProcess (string)                     aibom:dataset:collectionProcess
    provenance                provenance[]                                   aibom:dataset:provenance:<i>
    statistics                statistics[]{type,value}                       aibom:dataset:statistics:<i>:type / :value

옮기는 규칙:

    이기는 값       목표에 이미 있는 값 → 도구 프로퍼티 (우선순위 순) → 내부 키 (aibom-internal:model:*, aibom-internal:dataset:*)
    쓴 원본         값이 목표에 쓰인 원본 프로퍼티는 두 목록에서 모두 지운다 (한 값이 출력에 두 번 나오지 않는다)
    진 원본         도구 프로퍼티는 남기고 로그에 적는다. 내부 키는 이기든 지든 전부 지운다
    목록 필드       기존 항목 뒤에 덧붙인다 (이름 없는 항목도 그대로 남긴다)
    스칼라 필드     비어 있을 때만 쓴다
    비어 버린 것    소비해서 비어 버린 목록·modelCard 만 없앤다. 원본이 하나도 없는 컴포넌트는 바이트 단위로 같다

두 번 돌려도 결과가 같다 (두 번째는 원본이 남아 있지 않다).

완성도 (단계 줄에 적는 "채운 수 of 채울 수 있는 수"). 컴포넌트마다 채울 수 있는 규제 필드:

    모델            위 네 필드
    허브 데이터셋   위 일곱 필드
    로컬 데이터     size, modality, statistics (파일만 보고 알 수 있는 것)

v0.6 의 나머지 필드는 세지 않는다.
"""
from __future__ import annotations

import json
import re
from typing import Iterable

from ..utils.log import detail
from .common.component import (DATA_TYPE, HF_DATASET_PURL_PREFIX, HYPERPARAMETER_BY_PROPERTY, HYPERPARAMETER_JSON,
                               INTERNAL_MODEL_PREFIX, INTERNAL_PREFIX, LOCAL_DATASET_REF_PREFIX, MODEL_TYPE)
from .common.stage import stage

FORMS = ("properties", "typed")                                   # 형태 목록
OUTPUT_PREFIX = "aibom:"                                          # 출력에 남는 properties 의 접두어 (정의서의 키)
PREFIX = "aibom:model:"                                           # 모델 규제 필드의 키 접두어
DATASET_PREFIX = "aibom:dataset:"                                 # 데이터셋 규제 필드의 키 접두어
# modality 에 들어갈 수 있는 값
MODALITIES = frozenset({"image", "text", "audio", "video", "sensor", "timeseries", "timestamp", "structured", "categorical",
                        "graph", "syntactic", "numeric", "other"})
# availability 에 들어갈 수 있는 값
AVAILABILITIES = frozenset({"clickthrough", "direct-download", "query", "registration", "scraping-script"})

# 원본 프로퍼티의 이름. hyperparameters 의 것은 common/component.py 의 HYPERPARAMETER_JSON, HYPERPARAMETER_BY_PROPERTY
# 단일 값 필드 — 우선순위 순
PARAMETER_COUNT_SOURCES = ("safetensors_total_parameters", "cdx:ai:parameterCount")
MAX_SIZE_SOURCES = ("genai:aibom:modelcard:contextLength", "cdx:ai:contextWindow")
# 목록 필드 — 있는 것을 모두 합친다 (중복 제거)
TECHNICAL_REQUIREMENT_SOURCES = ("owasp:aibom:distribution:runtimeRequirement", "cdx:ai:runtime")

_NON_NEGATIVE_INT = re.compile(r"^\+?\d+$")                       # 음이 아닌 정수 글자열

# 완성도 — 컴포넌트 종류별로 채울 수 있는 규제 필드
MODEL_FIELDS = ("hyperparameters", "parameterCount", "inputs maxSize", "technicalRequirements")
DATASET_FIELDS = ("size", "modality", "availability", "provenance", "intendedUse", "collectionProcess", "statistics")
LOCAL_DATASET_FIELDS = ("size", "modality", "statistics")        # 로컬 데이터 (나머지는 파일만 보고 알 수 없다)


# ── 진입점 ──────────────────────────────────────────────────────────────────

def place_regulation_fields(doc: dict, form: str = "properties") -> dict:
    """모델과 데이터셋 컴포넌트에 모아 둔 값을 규제 필드로 옮기고, 완성도를 단계 줄로 찍는다. 문서를 제자리에서 고치고 돌려준다.
        form   규제 필드를 넣는 형태 (properties, typed). 그 밖의 값이면 ValueError 다
    단계 줄의 예: "13 of 17 filled (models 8/8, datasets 5/9)", "nothing to fill" (종류별 괄호는 채울 수 있는 것이 있는 종류만)"""
    if form not in FORMS:
        raise ValueError(f"form 은 {FORMS} 중 하나여야 한다: {form!r}")
    for comp in _walk(doc.get("components") or []):
        if comp.get("type") == MODEL_TYPE:
            _apply_component(comp, form)
        elif comp.get("type") == DATA_TYPE:
            _apply_dataset(comp, form)
    stage("Placing regulation fields", _coverage_text(doc, form))
    return doc


def drop_tool_properties(doc: dict) -> dict:
    """문서 어디에 있든 properties 목록에서 aibom:* 가 아닌 항목을 지우고 문서를 돌려준다.
    비어 버린 목록과, 그래서 비어 버린 객체(properties 만 있던 environmentalConsiderations 등)는 없앤다. 원래 비어 있던 것은 그대로 둔다.
    도구가 낸 properties 는 값과 뜻을 sure-aibom 이 관리하지 않으므로 내보내지 않는다."""
    def walk(node) -> bool:
        """node 가 이번에 지워서 빈 객체가 되었는가."""
        if isinstance(node, list):
            for value in node:
                walk(value)
            return False
        if not isinstance(node, dict):
            return False
        removed = False
        props = node.get("properties")
        if isinstance(props, list):
            kept = [p for p in props if isinstance(p, dict) and str(p.get("name") or "").startswith(OUTPUT_PREFIX)]
            if kept:
                node["properties"] = kept
            else:
                del node["properties"]
                removed = True
        for key in list(node):
            if walk(node[key]):
                del node[key]
                removed = True
        return removed and not node
    walk(doc)
    return doc


def _coverage_text(doc: dict, form: str) -> str:
    """단계 줄에 적을 완성도 글을 돌려준다. 모델과 데이터셋마다 채운 규제 필드 수와 채울 수 있는 수를 센다."""
    counts = {"models": [0, 0], "datasets": [0, 0]}                # 종류 → [채운 수, 채울 수 있는 수]
    for comp in _walk(doc.get("components") or []):
        found = _coverage(comp, form)
        if found is None:
            continue
        filled, missing = found
        count = counts["models" if comp.get("type") == MODEL_TYPE else "datasets"]
        count[0] += len(filled)
        count[1] += len(filled) + len(missing)
        if missing:
            label = comp.get("bom-ref") or comp.get("name") or "?"
            detail(f"[form] {label}: {len(filled)}/{len(filled) + len(missing)} regulation fields filled, missing {', '.join(missing)}")
    total = sum(possible for _, possible in counts.values())
    if not total:
        return "nothing to fill"
    parts = [f"{kind} {filled}/{possible}" for kind, (filled, possible) in counts.items() if possible]
    return f"{sum(filled for filled, _ in counts.values())} of {total} filled ({', '.join(parts)})"


def _coverage(comp: dict, form: str) -> tuple[list[str], list[str]] | None:
    """컴포넌트의 규제 필드를 (채운 것, 빈 것)으로 나눠 돌려준다. 모델·데이터셋이 아니면 None 이다."""
    if comp.get("type") == MODEL_TYPE:
        target = (_TypedTarget if form == "typed" else _PropertiesTarget)(comp)
        fields = MODEL_FIELDS
        filled = {"hyperparameters": bool(target.get_hyperparameters()),
                  "parameterCount": target.get_parameter_count() is not None,
                  "inputs maxSize": target.get_max_size() is not None,
                  "technicalRequirements": bool(target.get_technical_requirements())}
    elif comp.get("type") == DATA_TYPE and _is_dataset(comp):
        target = (_DatasetTypedTarget if form == "typed" else _DatasetPropertiesTarget)(comp)
        fields = LOCAL_DATASET_FIELDS if str(comp.get("bom-ref") or "").startswith(LOCAL_DATASET_REF_PREFIX) else DATASET_FIELDS
        filled = {f: (bool(target.get_statistics()) if f == "statistics"
                      else bool(target.get_list(f)) if f in ("modality", "provenance")
                      else target.get_scalar(f) is not None) for f in fields}
    else:
        return None
    return [f for f in fields if filled[f]], [f for f in fields if not filled[f]]


def _is_dataset(comp: dict) -> bool:
    """type=data 가운데 데이터셋인가 (data[] 에 dataset 항목이 있거나 허브 데이터셋 purl 이 있다. cdxgen 의 apt 저장소 설정은 아니다)."""
    return any(isinstance(d, dict) and d.get("type") == "dataset" for d in comp.get("data") or []) \
        or str(comp.get("purl") or "").startswith(HF_DATASET_PURL_PREFIX)


def _walk(components: Iterable[dict]):
    """컴포넌트와 그 안에 든 컴포넌트를 차례로 내놓는다."""
    for c in components:
        yield c
        yield from _walk(c.get("components") or [])


def _apply_component(comp: dict, form: str) -> None:
    """모델 컴포넌트의 네 규제 필드를 form 의 자리로 옮기고, 쓴 원본 프로퍼티와 내부 키를 지운다. 원본이 없는 컴포넌트는 손대지 않는다."""
    label = comp.get("bom-ref") or comp.get("name") or "?"
    target = (_TypedTarget if form == "typed" else _PropertiesTarget)(comp)
    consumed: list[dict] = []
    consumed += _hyperparameters(comp, target, label)
    consumed += _parameter_count(comp, target, label)
    consumed += _max_size(comp, target, label)
    consumed += _technical_requirements(comp, target, label)
    consumed += _internal(comp)                                   # 내부 키는 이기든 지든 전부 지운다
    if consumed:                                                  # 아무것도 소비하지 않았으면 컴포넌트에 손대지 않는다
        _remove(comp, consumed)
        target.finish()


# ── 필드별 ───────────────────────────────────────────────────────────────────

def _hyperparameters(comp: dict, target: "_Target", label: str) -> list[dict]:
    """hyperparameters 를 원본들에서 모아 target 에 덧붙이고, 소비한 원본 프로퍼티를 돌려준다. 이미 있는 이름과 값이 다른 원본은 쓰지 않는다."""
    by_name: dict[str, str] = {e["name"]: e["value"] for e in target.get_hyperparameters()}
    added: list[dict] = []                                        # 새로 붙이는 항목만 — 기존 항목은 손대지 않는다
    consumed: list[dict] = []

    def take(name: str, value: str) -> bool:
        """이름이 없으면 추가, 같은 값이면 이미 있는 것으로 침. 값이 다르면 False."""
        if name not in by_name:
            by_name[name] = value
            added.append({"name": name, "value": value})
        return by_name[name] == value

    # JSON 객체 문자열은 키 하나라도 어긋나면 통째로 남긴다 (일부만 지울 수 없고, 값이 두 곳에 나오면 안 된다)
    for prop in _sources(comp, HYPERPARAMETER_JSON):
        parsed = _json_object(prop["value"])
        if parsed is None:
            detail(f"[form] {label}: {HYPERPARAMETER_JSON} is not a JSON object, left as is")
            continue
        pairs = {k: _stringify(v) for k, v in parsed.items()}
        conflicts = {k: v for k, v in pairs.items() if k in by_name and by_name[k] != v}
        if conflicts:
            detail(f"[form] {label}: hyperparameters {sorted(conflicts)} differ from existing values, {HYPERPARAMETER_JSON} left as is")
            continue
        for k, v in pairs.items():
            take(k, v)
        consumed.append(prop)
    for source, name in HYPERPARAMETER_BY_PROPERTY.items():
        for prop in _sources(comp, source):
            if take(name, prop["value"]):
                consumed.append(prop)
            else:
                detail(f"[form] {label}: hyperparameters[{name}]={prop['value']!r} differs from {by_name[name]!r}, {source} left as is")
    for name, value in _Bag(_internal(comp), INTERNAL_MODEL_PREFIX).named_pairs("hyperparameters"):
        if not take(name, value):                                 # 내부 키는 뒤에 본다 — 도구가 준 값이 먼저다
            detail(f"[form] {label}: hyperparameters[{name}]={value!r} differs from {by_name[name]!r}, dropped")
    if added:
        target.add_hyperparameters(added)
    return consumed


def _parameter_count(comp: dict, target: "_Target", label: str) -> list[dict]:
    """parameterCount 를 원본들에서 골라 target 이 비어 있으면 쓰고, 소비한 원본 프로퍼티를 돌려준다. 음이 아닌 정수가 아닌 원본은 쓰지 않는다."""
    candidates: list[tuple[object, dict]] = []
    internal = [p for p in _internal(comp) if p["name"] == INTERNAL_MODEL_PREFIX + "parameterCount"]
    for prop in [p for source in PARAMETER_COUNT_SOURCES for p in _sources(comp, source)] + internal:
        n = _non_negative_int(prop["value"])
        if n is None:
            detail(f"[form] {label}: {prop['name']}={prop['value']!r} is not a non-negative integer, not promoted")
        else:
            candidates.append((n, prop))
    existing = target.get_parameter_count()
    if existing is not None and not isinstance(existing, int) and candidates:
        detail(f"[form] {label}: existing parameterCount={existing!r} is not a non-negative integer, kept as is and sources left")
    winner, consumed = _resolve(existing, candidates, "parameterCount", label)
    if consumed and existing is None:
        target.set_parameter_count(winner)
    return consumed


def _max_size(comp: dict, target: "_Target", label: str) -> list[dict]:
    """inputs maxSize 를 원본들에서 골라 target 이 비어 있으면 쓰고, 소비한 원본 프로퍼티를 돌려준다."""
    candidates = [(prop["value"], prop) for source in MAX_SIZE_SOURCES for prop in _sources(comp, source)]
    candidates += [(p["value"], p) for p in _internal(comp) if p["name"] == INTERNAL_MODEL_PREFIX + "maxSize"]
    existing = target.get_max_size()
    winner, consumed = _resolve(existing, candidates, "inputs[0].maxSize", label)
    if consumed and existing is None:
        target.set_max_size(winner)
    return consumed


def _technical_requirements(comp: dict, target: "_Target", label: str) -> list[dict]:
    """technicalRequirements 를 원본들에서 모두 모아 (중복 제거) target 에 덧붙이고, 소비한 원본 프로퍼티를 돌려준다."""
    values = list(target.get_technical_requirements())
    added: list[str] = []
    consumed: list[dict] = []
    for source in TECHNICAL_REQUIREMENT_SOURCES:
        for prop in _sources(comp, source):
            if prop["value"] not in values:
                values.append(prop["value"])
                added.append(prop["value"])
            consumed.append(prop)
    if added:
        target.add_technical_requirements(added)
    return consumed


# ── 원본 프로퍼티 찾기·지우기 ────────────────────────────────────────────────

def _sources(comp: dict, name: str) -> list[dict]:
    """component.properties 와 modelCard.properties 에서 이름이 name 인 프로퍼티(원본 객체)를 돌려준다. 값이 문자열인 것만."""
    lists = (comp.get("properties") or [], (comp.get("modelCard") or {}).get("properties") or [])
    return [p for props in lists for p in props if p.get("name") == name and isinstance(p.get("value"), str)]


def _internal(comp: dict) -> list[dict]:
    """component.properties 의 aibom-internal:model:* 프로퍼티(원본 객체)를 돌려준다. 값이 문자열인 것만."""
    return [p for p in comp.get("properties") or []
            if isinstance(p.get("name"), str) and p["name"].startswith(INTERNAL_MODEL_PREFIX)
            and isinstance(p.get("value"), str)]


def _remove(comp: dict, consumed: list[dict]) -> None:
    """소비한 프로퍼티를 component.properties 와 modelCard.properties 에서 지운다."""
    ids = {id(p) for p in consumed}
    _remove_from(comp, ids)
    card = comp.get("modelCard")
    if card:
        _remove_from(card, ids)


def _remove_from(owner: dict, ids: set[int]) -> None:
    """owner.properties 에서 소비한 항목을 지운다. 그래서 비어 버린 목록만 없앤다 (원래 비어 있던 목록은 그대로 둔다)."""
    props = owner.get("properties")
    if not props:
        return
    owner["properties"] = [p for p in props if id(p) not in ids]
    if not owner["properties"]:
        del owner["properties"]


def _resolve(existing, candidates: list[tuple[object, dict]], field: str, label: str) -> tuple[object, list[dict]]:
    """단일 값 필드의 (이긴 값, 소비한 후보)를 돌려준다.
        이긴 값       목표에 있는 값. 없으면 우선순위 첫 후보
        소비한 후보   이긴 값과 같은 후보. 다른 후보는 남기고 로그에 적는다"""
    winner = existing if existing is not None else (candidates[0][0] if candidates else None)
    consumed: list[dict] = []
    for value, prop in candidates:
        if value == winner:
            consumed.append(prop)
        else:
            verb = "dropped" if prop["name"].startswith(INTERNAL_MODEL_PREFIX) else "left as is"
            detail(f"[form] {label}: {field}: {prop['name']}={prop['value']!r} differs from {winner!r}, {verb}")
    return winner, consumed


# ── 데이터셋 ─────────────────────────────────────────────────────────────────

def _apply_dataset(comp: dict, form: str) -> None:
    """데이터셋 컴포넌트의 aibom-internal:dataset:* 를 form 의 자리로 옮기고 지운다. 내부 키가 없는 컴포넌트는 손대지 않는다."""
    internal = [p for p in comp.get("properties") or [] if isinstance(p.get("name"), str) and p["name"].startswith(INTERNAL_PREFIX)
                and isinstance(p.get("value"), str)]
    if not internal:
        return
    label = comp.get("bom-ref") or comp.get("name") or "?"
    facts = _Bag(internal, INTERNAL_PREFIX)
    target = (_DatasetTypedTarget if form == "typed" else _DatasetPropertiesTarget)(comp)

    for field, valid in (("size", None), ("availability", AVAILABILITIES), ("intendedUse", None), ("collectionProcess", None)):
        value = facts.scalar(field)
        if value is None:
            continue
        if field == "size":
            value = _non_negative_int(value)
            if value is None:
                detail(f"[form] {label}: size={facts.scalar(field)!r} is not a non-negative integer, not promoted")
                continue
        elif valid and value not in valid:
            detail(f"[form] {label}: {field}={value!r} is not an allowed value, not promoted")
            continue
        existing = target.get_scalar(field)
        if existing is None:
            target.set_scalar(field, value)
        elif existing != value:
            detail(f"[form] {label}: {field} already has {existing!r}, {value!r} dropped")

    for field in ("modality", "provenance"):
        have = target.get_list(field)
        new: list[str] = []
        for value in facts.indexed(field):
            if field == "modality" and value not in MODALITIES:
                detail(f"[form] {label}: modality={value!r} is not an allowed value, not promoted")
            elif value not in have and value not in new:
                new.append(value)
        if new:
            target.add_list(field, new)

    have_stats = dict(target.get_statistics())
    new_stats: list[tuple[str, str]] = []
    for kind, value in facts.statistics():
        if kind in have_stats:
            if have_stats[kind] != value:
                detail(f"[form] {label}: statistics[{kind}] already has {have_stats[kind]!r}, {value!r} dropped")
        elif kind not in dict(new_stats):
            new_stats.append((kind, value))
    if new_stats:
        target.add_statistics(new_stats)

    _remove_from(comp, {id(p) for p in internal})                 # 내부 키는 이기든 지든 전부 지운다


class _Bag:
    """aibom-internal:* 프로퍼티 목록을 접두어를 뗀 이름 → 값으로 읽는다."""

    def __init__(self, props: list[dict], prefix: str) -> None:
        """props 의 이름에서 prefix 를 떼어 이름 → 값으로 둔다."""
        self.values = {p["name"][len(prefix):]: p["value"] for p in props}

    def scalar(self, field: str) -> str | None:
        """field 의 값을 돌려준다. 없으면 None 이다."""
        return self.values.get(field)

    def indexed(self, field: str, leaf: str | None = None) -> list[str]:
        """field:<i>[:leaf] 의 값들을 인덱스 순으로 돌려준다."""
        return [v for _, v in self._indexed_pairs(field, leaf)]

    def statistics(self) -> list[tuple[str, str]]:
        """statistics 를 (type, value) 목록으로 돌려준다."""
        return self.named_pairs("statistics", "type")

    def named_pairs(self, field: str, key_leaf: str = "name") -> list[tuple[str, str]]:
        """field:<i>:<key_leaf> 와 field:<i>:value 를 짝지어 (키, 값) 목록으로 돌려준다. 인덱스 순이고, 짝이 없는 것은 버린다."""
        keys = dict(self._indexed_pairs(field, key_leaf))
        values = dict(self._indexed_pairs(field, "value"))
        return [(keys[i], values[i]) for i in sorted(keys) if i in values]

    def _indexed_pairs(self, field: str, leaf: str | None = None) -> list[tuple[int, str]]:
        """field:<i>[:leaf] 항목을 (i, 값) 목록으로 돌려준다. 인덱스 순이다."""
        pattern = re.compile(rf"^{re.escape(field)}:(\d+){':' + re.escape(leaf) if leaf else ''}$")
        found = []
        for key, value in self.values.items():
            m = pattern.match(key)
            if m:
                found.append((int(m[1]), value))
        return sorted(found)


# ── 값 변환 ──────────────────────────────────────────────────────────────────

def _json_object(raw: str) -> dict | None:
    """JSON 객체 문자열을 dict 로 돌려준다. JSON 이 아니거나 객체가 아니면 None 이다."""
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _stringify(value) -> str:
    """하이퍼파라미터 값을 문자열로 돌려준다. 문자열이 아닌 JSON 값은 JSON 표기 그대로다 (512 → "512", true → "true")."""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _non_negative_int(raw: str) -> int | None:
    """음이 아닌 정수로 읽히는 문자열을 int 로 돌려준다. 아니면 None 이다."""
    raw = raw.strip()
    return int(raw) if _NON_NEGATIVE_INT.match(raw) else None


# ── 목표 — 두 형태를 같은 인터페이스로 ────────────────────────────────────────

class _Target:
    """모델의 규제 필드를 읽고 쓰는 자리. 두 형태가 같은 함수들을 갖는다. 읽기는 이미 있는 값, 목록은 뒤에 덧붙이기, 스칼라는 비어 있을 때만 쓰기."""

    def __init__(self, comp: dict) -> None:
        """comp 는 값을 읽고 쓸 모델 컴포넌트다."""
        self.comp = comp

    def finish(self) -> None:
        """소비만 하고 아무것도 쓰지 않아 비어 버린 modelCard 를 없앤다."""
        card = self.comp.get("modelCard")
        if card is not None and not card:
            del self.comp["modelCard"]

    def get_hyperparameters(self) -> list[dict]:
        """이름이 문자열인 기존 hyperparameters 항목을 {name, value} 목록으로 돌려준다 (value 가 없으면 ""). 이름 없는 항목은 읽지도 지우지도 않는다."""
        ...

    def add_hyperparameters(self, entries: list[dict]) -> None:
        """hyperparameters 항목({name, value})을 기존 항목 뒤에 덧붙인다."""
        ...

    def get_parameter_count(self) -> object | None:
        """parameterCount 를 돌려준다.
            정수로 읽힌다       int
            정수가 아니다       원문 그대로 (그래도 이미 있는 값이 이긴다)
            없다                None"""
        ...

    def set_parameter_count(self, value: int) -> None:
        """parameterCount 를 쓴다."""
        ...

    def get_max_size(self) -> object | None:
        """inputs maxSize 를 돌려준다. 없으면 None 이다."""
        ...

    def set_max_size(self, value: str) -> None:
        """inputs maxSize 를 쓴다."""
        ...

    def get_technical_requirements(self) -> list[str]:
        """technicalRequirements 목록을 돌려준다."""
        ...

    def add_technical_requirements(self, values: list[str]) -> None:
        """technicalRequirements 를 기존 항목 뒤에 덧붙인다."""
        ...


class _TypedTarget(_Target):
    """typed 형. CycloneDX v0.6 스키마의 타입 있는 필드(modelCard.modelParameters, modelCard.considerations)에 싣는다."""

    def get_hyperparameters(self) -> list[dict]:
        """modelParameters.hyperparameters[] 를 읽는다."""
        return [{"name": h["name"], "value": h.get("value", "")}                    # 스키마상 name·value 모두 선택이다
                for h in self._params(False).get("hyperparameters") or [] if isinstance(h, dict) and isinstance(h.get("name"), str)]

    def add_hyperparameters(self, entries: list[dict]) -> None:
        """modelParameters.hyperparameters[] 에 덧붙인다."""
        self._params(True).setdefault("hyperparameters", []).extend(entries)

    def get_parameter_count(self) -> object | None:
        """modelParameters.parameterCount 를 읽는다."""
        return self._params(False).get("parameterCount")

    def set_parameter_count(self, value: int) -> None:
        """modelParameters.parameterCount 에 쓴다."""
        self._params(True)["parameterCount"] = value

    def get_max_size(self) -> object | None:
        """modelParameters.inputs[0].maxSize 를 읽는다."""
        inputs = self._params(False).get("inputs") or []
        return inputs[0].get("maxSize") if inputs and isinstance(inputs[0], dict) else None

    def set_max_size(self, value: str) -> None:
        """modelParameters.inputs[0].maxSize 에 쓴다. inputs 가 비어 있으면 항목을 만든다."""
        inputs = self._params(True).setdefault("inputs", [])
        if not inputs:
            inputs.append({})                                     # format 은 스키마상 필수가 아니다
        inputs[0]["maxSize"] = value

    def get_technical_requirements(self) -> list[str]:
        """considerations.technicalRequirements[] 를 읽는다 (문자열만)."""
        return [v for v in self._considerations(False).get("technicalRequirements") or [] if isinstance(v, str)]

    def add_technical_requirements(self, values: list[str]) -> None:
        """considerations.technicalRequirements[] 에 덧붙인다."""
        self._considerations(True).setdefault("technicalRequirements", []).extend(values)

    def _params(self, create: bool) -> dict:
        """modelCard.modelParameters 를 돌려준다. 없으면 create 일 때는 만들고, 아니면 빈 dict 다."""
        card = self.comp.setdefault("modelCard", {}) if create else (self.comp.get("modelCard") or {})
        return card.setdefault("modelParameters", {}) if create else (card.get("modelParameters") or {})

    def _considerations(self, create: bool) -> dict:
        """modelCard.considerations 를 돌려준다. 없으면 create 일 때는 만들고, 아니면 빈 dict 다."""
        card = self.comp.setdefault("modelCard", {}) if create else (self.comp.get("modelCard") or {})
        return card.setdefault("considerations", {}) if create else (card.get("considerations") or {})


class _PropertyBag:
    """properties 목록을 정의서의 키로 읽고 쓰는 공통 코드. 목록의 자리(_props, _append)는 하위 클래스가 정한다."""

    def __init__(self, comp: dict) -> None:
        """comp 는 properties 를 읽고 쓸 컴포넌트다."""
        self.comp = comp

    def _value(self, name: str) -> object | None:
        """이름이 name 인 첫 프로퍼티의 값을 돌려준다. 없으면 None 이다."""
        return next((p.get("value") for p in self._props() if p.get("name") == name), None)

    def _indexed(self, prefix: str, leaf: str | None = None) -> list[tuple[int, str]]:
        """prefix:<i>[:leaf] 항목을 (i, 값) 목록으로 돌려준다. 인덱스 순이고, 값이 문자열인 것만."""
        pattern = re.compile(rf"^{re.escape(prefix)}:(\d+){':' + re.escape(leaf) if leaf else ''}$")
        found = [(int(m[1]), p["value"]) for p in self._props()
                 if (m := pattern.match(p.get("name") or "")) and isinstance(p.get("value"), str)]
        return sorted(found)

    def _next_index(self, prefix: str) -> int:
        """prefix:<i>… 가 쓰는 인덱스의 다음 번호를 돌려준다 (기존 항목은 번호를 바꾸지 않고 뒤에 이어 붙인다)."""
        pattern = re.compile(rf"^{re.escape(prefix)}:(\d+)(?::|$)")
        used = [int(m[1]) for p in self._props() if (m := pattern.match(p.get("name") or ""))]
        return max(used) + 1 if used else 0

    def _props(self) -> list[dict]:
        """읽을 properties 목록을 돌려준다."""
        ...

    def _append(self, new: list[dict]) -> None:
        """properties 목록에 new 를 덧붙인다."""
        ...


class _PropertiesTarget(_PropertyBag, _Target):
    """properties 형. 정의서(aibom-v0.6-properties.md)의 aibom:model:* 키로 modelCard.properties 에 싣는다."""

    def get_hyperparameters(self) -> list[dict]:
        """aibom:model:hyperparameters:<i>:name / :value 를 읽는다."""
        names = dict(self._indexed(PREFIX + "hyperparameters", "name"))
        values = dict(self._indexed(PREFIX + "hyperparameters", "value"))
        return [{"name": names[i], "value": values.get(i, "")} for i in sorted(names)]

    def add_hyperparameters(self, entries: list[dict]) -> None:
        """aibom:model:hyperparameters:<i>:name / :value 로 덧붙인다."""
        start = self._next_index(PREFIX + "hyperparameters")
        new = []
        for i, e in enumerate(entries, start):
            new += [{"name": f"{PREFIX}hyperparameters:{i}:name", "value": e["name"]},
                    {"name": f"{PREFIX}hyperparameters:{i}:value", "value": e["value"]}]
        self._append(new)

    def get_parameter_count(self) -> object | None:
        """aibom:model:parameterCount 를 읽는다 (정수로 읽히면 int)."""
        v = self._value(PREFIX + "parameterCount")
        if isinstance(v, str):
            n = _non_negative_int(v)
            return v if n is None else n
        return v

    def set_parameter_count(self, value: int) -> None:
        """aibom:model:parameterCount 로 쓴다."""
        self._append([{"name": PREFIX + "parameterCount", "value": str(value)}])

    def get_max_size(self) -> object | None:
        """aibom:model:inputs:0:maxSize 를 읽는다."""
        return self._value(PREFIX + "inputs:0:maxSize")

    def set_max_size(self, value: str) -> None:
        """aibom:model:inputs:0:maxSize 로 쓴다."""
        self._append([{"name": PREFIX + "inputs:0:maxSize", "value": value}])

    def get_technical_requirements(self) -> list[str]:
        """aibom:model:technicalRequirements:<i> 를 읽는다."""
        return [v for _, v in self._indexed(PREFIX + "technicalRequirements")]

    def add_technical_requirements(self, values: list[str]) -> None:
        """aibom:model:technicalRequirements:<i> 로 덧붙인다."""
        start = self._next_index(PREFIX + "technicalRequirements")
        self._append([{"name": f"{PREFIX}technicalRequirements:{i}", "value": v} for i, v in enumerate(values, start)])

    def _props(self) -> list[dict]:
        """modelCard.properties 를 돌려준다."""
        return (self.comp.get("modelCard") or {}).get("properties") or []

    def _append(self, new: list[dict]) -> None:
        """modelCard.properties 에 덧붙인다. 없으면 만든다."""
        self.comp.setdefault("modelCard", {}).setdefault("properties", []).extend(new)


# ── 데이터셋 목표 — 두 형태를 같은 인터페이스로 ───────────────────────────────

class _DatasetTarget:
    """데이터셋의 규제 필드를 읽고 쓰는 자리. 두 형태가 같은 함수들을 갖는다.
    스칼라(size, availability, intendedUse, collectionProcess)는 비어 있을 때만 쓰고, 목록(modality, provenance, statistics)은 뒤에 덧붙인다."""

    def get_scalar(self, field: str) -> object | None:
        """스칼라 필드의 값을 돌려준다. 없으면 None 이다."""
        ...

    def set_scalar(self, field: str, value) -> None:
        """스칼라 필드에 값을 쓴다."""
        ...

    def get_list(self, field: str) -> list[str]:
        """목록 필드(modality, provenance)의 값들을 돌려준다."""
        ...

    def add_list(self, field: str, values: list[str]) -> None:
        """목록 필드(modality, provenance)에 값들을 덧붙인다."""
        ...

    def get_statistics(self) -> list[tuple[str, str]]:
        """statistics 를 (type, value) 목록으로 돌려준다."""
        ...

    def add_statistics(self, entries: list[tuple[str, str]]) -> None:
        """statistics 에 (type, value) 들을 덧붙인다."""
        ...


class _DatasetTypedTarget(_DatasetTarget):
    """typed 형. v0.6 componentData 필드로 data[0] 에 싣는다. data[] 가 없으면 만든다."""

    def __init__(self, comp: dict) -> None:
        """comp 는 값을 읽고 쓸 데이터셋 컴포넌트다."""
        self.comp = comp

    def get_scalar(self, field: str) -> object | None:
        """data[0] 의 필드를 읽는다 (availability 는 contents.availability)."""
        entry = self._entry(False)
        return (entry.get("contents") or {}).get("availability") if field == "availability" else entry.get(field)

    def set_scalar(self, field: str, value) -> None:
        """data[0] 의 필드에 쓴다 (availability 는 contents.availability)."""
        entry = self._entry(True)
        if field == "availability":
            entry.setdefault("contents", {})["availability"] = value
        else:
            entry[field] = value

    def get_list(self, field: str) -> list[str]:
        """data[0] 의 목록 필드를 읽는다 (문자열만)."""
        return [v for v in self._entry(False).get(field) or [] if isinstance(v, str)]

    def add_list(self, field: str, values: list[str]) -> None:
        """data[0] 의 목록 필드에 덧붙인다."""
        self._entry(True).setdefault(field, []).extend(values)

    def get_statistics(self) -> list[tuple[str, str]]:
        """data[0].statistics[] 를 읽는다 (type 이 문자열인 것만)."""
        return [(s["type"], s.get("value", "")) for s in self._entry(False).get("statistics") or []
                if isinstance(s, dict) and isinstance(s.get("type"), str)]

    def add_statistics(self, entries: list[tuple[str, str]]) -> None:
        """data[0].statistics[] 에 {type, value} 로 덧붙인다."""
        self._entry(True).setdefault("statistics", []).extend({"type": t, "value": v} for t, v in entries)

    def _entry(self, create: bool) -> dict:
        """data[0] 을 돌려준다. data[] 가 없으면 create 일 때는 dataset 항목을 만들고, 아니면 빈 dict 다."""
        data = self.comp.get("data") or []
        if not data:
            if not create:
                return {}
            data = self.comp["data"] = [{"type": "dataset", "name": self.comp.get("name", "")}]
        return data[0]


class _DatasetPropertiesTarget(_PropertyBag, _DatasetTarget):
    """properties 형. 정의서의 aibom:dataset:* 키로 component.properties 에 싣는다 (componentData 에는 properties 자리가 없다)."""

    def get_scalar(self, field: str) -> object | None:
        """aibom:dataset:<field> 를 읽는다 (size 는 정수로 읽히면 int)."""
        v = self._value(DATASET_PREFIX + field)
        if field == "size" and isinstance(v, str):
            n = _non_negative_int(v)
            return v if n is None else n
        return v

    def set_scalar(self, field: str, value) -> None:
        """aibom:dataset:<field> 로 쓴다."""
        self._append([{"name": DATASET_PREFIX + field, "value": str(value)}])

    def get_list(self, field: str) -> list[str]:
        """aibom:dataset:<field>:<i> 를 읽는다."""
        return [v for _, v in self._indexed(DATASET_PREFIX + field)]

    def add_list(self, field: str, values: list[str]) -> None:
        """aibom:dataset:<field>:<i> 로 덧붙인다."""
        start = self._next_index(DATASET_PREFIX + field)
        self._append([{"name": f"{DATASET_PREFIX}{field}:{i}", "value": v} for i, v in enumerate(values, start)])

    def get_statistics(self) -> list[tuple[str, str]]:
        """aibom:dataset:statistics:<i>:type / :value 를 읽는다."""
        types = dict(self._indexed(DATASET_PREFIX + "statistics", "type"))
        values = dict(self._indexed(DATASET_PREFIX + "statistics", "value"))
        return [(types[i], values.get(i, "")) for i in sorted(types)]

    def add_statistics(self, entries: list[tuple[str, str]]) -> None:
        """aibom:dataset:statistics:<i>:type / :value 로 덧붙인다."""
        start = self._next_index(DATASET_PREFIX + "statistics")
        new = []
        for i, (t, v) in enumerate(entries, start):
            new += [{"name": f"{DATASET_PREFIX}statistics:{i}:type", "value": t}, {"name": f"{DATASET_PREFIX}statistics:{i}:value", "value": v}]
        self._append(new)

    def _props(self) -> list[dict]:
        """component.properties 를 돌려준다."""
        return self.comp.get("properties") or []

    def _append(self, new: list[dict]) -> None:
        """component.properties 에 덧붙인다. 없으면 만든다."""
        self.comp.setdefault("properties", []).extend(new)
