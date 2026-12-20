"""CycloneDX 문서에 자리가 없어 SPDX 출력에만 나가는 값. 데이터셋의 역할과 시각이다.

    Facts               그 값을 담는 자료형. 스캔 한 번에 하나를 쓴다
    note_release_time   컴포넌트에 공개한 시각 적어 두기
    note_role           모델 컴포넌트에 데이터셋의 역할 적어 두기
    repoint_roles       적어 둔 역할이 가리키는 데이터셋 바꾸기
    move_notes          컴포넌트에 적어 둔 값을 Facts 로 옮기기

Facts 가 담는 값은 둘이다.
    roles   (모델 bom-ref, 데이터셋 bom-ref) → {"training", "evaluation"}
            모델 카드의 datasets(학습), model-index 결과의 dataset(평가), GGUF 헤더의 general.datasets(학습).
            SPDX 에서 trainedOn, testedOn 관계가 된다. CycloneDX 는 dependsOn 뿐이라 구분을 적을 자리가 없다
    times   bom-ref → {"builtTime" | "releaseTime": "YYYY-MM-DDTHH:MM:SSZ"}
            이미지의 org.opencontainers.image.created 라벨(builtTime), 허브 모델과 데이터셋 응답의 lastModified(releaseTime).
            CycloneDX 에는 컴포넌트 단위 시각 필드가 없다

Facts 로 옮기기 전에는 값을 그 컴포넌트의 프로퍼티로 적어 둔다. 이 프로퍼티는 출력에 남지 않는다. builtTime 은 적어 두지 않는다.
    프로퍼티 이름                     적는 컴포넌트     값
    aibom-internal:spdx:releaseTime   모델, 데이터셋    공개한 시각 ("YYYY-MM-DDTHH:MM:SSZ")
    aibom-internal:spdx:trainedOn     모델              학습에 쓴 데이터셋의 bom-ref. 데이터셋마다 하나씩 적는다
    aibom-internal:spdx:testedOn      모델              평가에 쓴 데이터셋의 bom-ref. 데이터셋마다 하나씩 적는다
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable

RELATIONSHIP_BY_ROLE = {"training": "trainedOn", "evaluation": "testedOn"}   # 데이터셋의 역할 (학습, 평가) → SPDX 관계의 종류
TIME_KEYS = ("builtTime", "releaseTime")                                      # 시각의 종류 (만든 시각, 공개한 시각)
_DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}")            # 날짜와 시각이 다 있는 글의 앞머리 (2024-05-01T12:00:00)
_NOTE_PREFIX = "aibom-internal:spdx:"                                         # 값을 적어 두는 프로퍼티 이름의 앞머리
_RELEASE_TIME = _NOTE_PREFIX + "releaseTime"                                  # 공개한 시각을 적어 두는 프로퍼티의 이름
_ROLE_BY_NAME = {_NOTE_PREFIX + rel: role for role, rel in RELATIONSHIP_BY_ROLE.items()}   # 역할을 적어 두는 프로퍼티의 이름 → 역할


@dataclass
class Facts:
    """CycloneDX 문서에 자리가 없어 SPDX 출력에만 나가는 값 (머리 설명)."""
    roles: dict[tuple[str, str], set[str]] = field(default_factory=dict)   # (모델 bom-ref, 데이터셋 bom-ref) → 역할들
    times: dict[str, dict[str, str]] = field(default_factory=dict)         # bom-ref → {시각의 종류: 시각}

    def add_role(self, model_ref: str, dataset_ref: str, role: str) -> None:
        """모델이 데이터셋을 쓴 역할을 적는다 (training, evaluation)."""
        if role not in RELATIONSHIP_BY_ROLE:
            raise ValueError(f"role 은 {tuple(RELATIONSHIP_BY_ROLE)} 중 하나여야 한다: {role!r}")
        self.roles.setdefault((model_ref, dataset_ref), set()).add(role)

    def set_time(self, ref: str, key: str, value) -> None:
        """컴포넌트의 시각을 적는다. value 가 읽을 수 있는 날짜와 시각이 아니면 아무것도 하지 않는다. 이미 있는 값은 덮어쓴다."""
        if key not in TIME_KEYS:
            raise ValueError(f"key 는 {TIME_KEYS} 중 하나여야 한다: {key!r}")
        stamp = _normalize_time(value)
        if stamp:
            self.times.setdefault(ref, {})[key] = stamp

    def repoint_all(self, renamed: dict[str, str]) -> None:
        """bom-ref 여럿을 한 번에 옮긴다. renamed 는 옛 bom-ref → 새 bom-ref 다. 적힌 순서는 그대로 둔다.
        같은 bom-ref 로 모이는 것은 역할은 합치고, 시각은 먼저 적힌 값을 남긴다."""
        roles: dict[tuple[str, str], set[str]] = {}
        for (model, dataset), names in self.roles.items():
            roles.setdefault((renamed.get(model, model), renamed.get(dataset, dataset)), set()).update(names)
        times: dict[str, dict[str, str]] = {}
        for ref, stamps in self.times.items():
            target = times.setdefault(renamed.get(ref, ref), {})
            for key, value in stamps.items():
                target.setdefault(key, value)
        self.roles, self.times = roles, times


def note_release_time(comp: dict, value) -> None:
    """컴포넌트에 공개한 시각을 프로퍼티로 적어 둔다. value 가 읽을 수 있는 날짜와 시각이 아니면 아무것도 하지 않는다. 이미 적어 둔 시각은 지우고 적는다."""
    stamp = _normalize_time(value)
    if stamp:
        props = _properties(comp)
        props[:] = [p for p in props if not (isinstance(p, dict) and p.get("name") == _RELEASE_TIME)]
        props.append({"name": _RELEASE_TIME, "value": stamp})


def note_role(model: dict, dataset_ref: str, role: str) -> None:
    """모델 컴포넌트에, 모델이 데이터셋을 쓴 역할을 프로퍼티로 적어 둔다 (training, evaluation). 같은 것을 이미 적어 두었으면 그대로 둔다."""
    if role not in RELATIONSHIP_BY_ROLE:
        raise ValueError(f"role 은 {tuple(RELATIONSHIP_BY_ROLE)} 중 하나여야 한다: {role!r}")
    entry = {"name": _NOTE_PREFIX + RELATIONSHIP_BY_ROLE[role], "value": dataset_ref}
    props = _properties(model)
    if entry not in props:
        props.append(entry)


def repoint_roles(components: Iterable[dict], old: str, new: str) -> None:
    """컴포넌트들에 적어 둔 역할 가운데 데이터셋 old 를 가리키는 것을 new 를 가리키게 한다.
    old 를 가리키던 프로퍼티는 지우고, new 를 가리키는 같은 역할이 그 컴포넌트에 없을 때만 properties 의 맨 뒤에 적는다."""
    if old == new:
        return
    for comp in components:
        props = comp.get("properties")
        if not isinstance(props, list):
            continue
        moved = [p["name"] for p in props if isinstance(p, dict) and p.get("name") in _ROLE_BY_NAME and p.get("value") == old]
        if not moved:
            continue
        props[:] = [p for p in props if not (isinstance(p, dict) and p.get("name") in _ROLE_BY_NAME and p.get("value") == old)]
        for name in moved:
            entry = {"name": name, "value": new}
            if entry not in props:
                props.append(entry)


def move_notes(comp: dict, ref: str, facts: Facts) -> None:
    """컴포넌트에 적어 둔 값을 facts 에 bom-ref ref 의 것으로 옮기고, 그 프로퍼티를 컴포넌트에서 지운다. 적어 둔 것이 없으면 컴포넌트는 그대로다.
    공개한 시각이 여럿이면 먼저 나온 값을 쓴다. properties 는 남은 것으로 새 목록을 만들어 넣고 (원래 목록은 그대로다), 남은 것이 없으면 없앤다."""
    props = comp.get("properties")
    if not isinstance(props, list):
        return
    kept: list = []
    for p in props:
        name = p.get("name") if isinstance(p, dict) else None
        if name == _RELEASE_TIME:
            if "releaseTime" not in facts.times.get(ref, {}):
                facts.set_time(ref, "releaseTime", p.get("value"))
        elif name in _ROLE_BY_NAME:
            if isinstance(p.get("value"), str):
                facts.add_role(ref, p["value"], _ROLE_BY_NAME[name])
        else:
            kept.append(p)
    if len(kept) == len(props):
        return
    if kept:
        comp["properties"] = kept
    else:
        del comp["properties"]


def _properties(comp: dict) -> list:
    """컴포넌트의 properties 목록을 돌려준다. 없거나 목록이 아니면 빈 목록을 만들어 넣고 돌려준다."""
    props = comp.get("properties")
    if not isinstance(props, list):
        props = comp["properties"] = []
    return props


def _normalize_time(value) -> str | None:
    """ISO 8601 날짜와 시각을 SPDX 의 DateTimeStamp 로 바꿔 돌려준다 ("YYYY-MM-DDTHH:MM:SSZ", UTC). 날짜만 있거나 읽지 못하면 None 이다.
    소수점 아래 초는 버리고, 시간대 표시가 없으면 UTC 로 본다."""
    if not isinstance(value, str) or not _DATE_TIME.match(value.strip()):
        return None
    try:
        stamp = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
