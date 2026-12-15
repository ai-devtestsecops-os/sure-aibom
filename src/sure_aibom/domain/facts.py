"""CycloneDX 문서에 자리가 없어 메모리로만 들고 가는 값. 파일로 쓰지 않고 BOM 에도 넣지 않는다. SPDX 로 변환할 때만 읽는다.

    Facts   그 값을 담는 자료형. 스캔 한 번에 하나를 쓴다

담는 값은 둘이다.
    roles   (모델 bom-ref, 데이터셋 bom-ref) → {"training", "evaluation"}
            모델 카드의 datasets(학습), model-index 결과의 dataset(평가), GGUF 헤더의 general.datasets(학습).
            SPDX 에서 trainedOn, testedOn 관계가 된다. CycloneDX 는 dependsOn 뿐이라 구분을 적을 자리가 없다
    times   bom-ref → {"builtTime" | "releaseTime": "YYYY-MM-DDTHH:MM:SSZ"}
            이미지의 org.opencontainers.image.created 라벨(builtTime), 허브 모델과 데이터셋 응답의 lastModified(releaseTime).
            CycloneDX 에는 컴포넌트 단위 시각 필드가 없다

bom-ref 가 바뀌면 값도 새 bom-ref 로 옮긴다 (하나는 repoint, 여럿은 repoint_all).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

ROLES = ("training", "evaluation")                                 # 데이터셋의 역할 (학습, 평가)
TIME_KEYS = ("builtTime", "releaseTime")                           # 시각의 종류 (만든 시각, 공개한 시각)
_DATE_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}")   # 날짜와 시각이 다 있는 글의 앞머리 (2024-05-01T12:00:00)


@dataclass
class Facts:
    """CycloneDX 문서에 자리가 없어 메모리로만 들고 가는 값 (머리 설명)."""
    roles: dict[tuple[str, str], set[str]] = field(default_factory=dict)   # (모델 bom-ref, 데이터셋 bom-ref) → 역할들
    times: dict[str, dict[str, str]] = field(default_factory=dict)         # bom-ref → {시각의 종류: 시각}

    def add_role(self, model_ref: str, dataset_ref: str, role: str) -> None:
        """모델이 데이터셋을 쓴 역할을 적는다 (training, evaluation)."""
        if role not in ROLES:
            raise ValueError(f"role 은 {ROLES} 중 하나여야 한다: {role!r}")
        self.roles.setdefault((model_ref, dataset_ref), set()).add(role)

    def set_time(self, ref: str, key: str, value) -> None:
        """컴포넌트의 시각을 적는다. value 가 읽을 수 있는 날짜와 시각이 아니면 아무것도 하지 않는다. 이미 있는 값은 덮어쓴다."""
        if key not in TIME_KEYS:
            raise ValueError(f"key 는 {TIME_KEYS} 중 하나여야 한다: {key!r}")
        stamp = _normalize_time(value)
        if stamp:
            self.times.setdefault(ref, {})[key] = stamp

    def repoint(self, old: str, new: str) -> None:
        """bom-ref old 로 적은 값을 new 로 옮긴다. new 에 이미 값이 있으면 역할은 더하고, 시각은 new 에 없는 종류만 가져온다."""
        if old == new:
            return
        for (model, dataset), roles in list(self.roles.items()):
            if old in (model, dataset):
                del self.roles[(model, dataset)]
                key = (new if model == old else model, new if dataset == old else dataset)
                self.roles.setdefault(key, set()).update(roles)
        moved = self.times.pop(old, None)
        if moved:
            target = self.times.setdefault(new, {})
            for k, v in moved.items():
                target.setdefault(k, v)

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
