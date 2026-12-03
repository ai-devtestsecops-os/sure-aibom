"""단계 줄과 요약 줄에 개수를 적는 글. controller(끝의 Wrote 줄), service(단계 줄), engine(단계 결과 문구)이 같이 쓴다.

    plural   수에 낱말을 붙인다. 1 이면 단수, 아니면 복수형으로 ("1 package", "3 packages")
    groups   컴포넌트를 packages · models · datasets · files (· other) 로 묶어 센 글 ("4 packages, 1 file")
"""
from __future__ import annotations

from .dataset_utils import is_dataset

# 요약의 묶음: CycloneDX type → S/M/D 와 파일. 목록에 없는 type(library, application, operating-system …)은 packages
_GROUP_ORDER = ("packages", "models", "datasets", "files", "other")
_SINGULAR = {"packages": "package", "models": "model", "datasets": "dataset", "files": "file", "other": "other"}


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def groups(components: list[dict], skip: tuple[str, ...] = ()) -> str:
    """컴포넌트를 packages · models · datasets · files (· other) 로 묶어 센다. 0 인 묶음은 뺀다."""
    counts = dict.fromkeys(_GROUP_ORDER, 0)
    for c in components:
        counts[_group_of(c)] += 1
    parts = [f"{n} {_SINGULAR[g] if n == 1 else g}" for g, n in counts.items() if n and g not in skip]
    return ", ".join(parts) or "nothing found"


def _group_of(comp: dict) -> str:
    """packages(S-BOM) · models(M-BOM) · datasets(D-BOM) · files, 그 어디도 아닌 type=data (cdxgen 의 apt 저장소 설정) 는 other."""
    kind = comp.get("type")
    if kind == "machine-learning-model":
        return "models"
    if kind == "file":
        return "files"
    if kind == "data":
        return "datasets" if is_dataset(comp) else "other"
    return "packages"
