"""scan 의 진행 줄. engine 의 단계 함수가 자기 단계를 마치면 이것으로 한 줄을 찍는다.

    [sure-aibom] Generating S-BOM (syft) ................... 12 libraries      단계 줄 (stage)
    [sure-aibom] Generating M-BOM (cdxgen) ................. failed: ...       실패한 단계 줄 (stage_failed). 오류의 나머지 줄은 그 아래에 들여서 찍는다
    [sure-aibom] warning: ...                                                  단계 줄에 딸린 줄 (note)
"""
from __future__ import annotations

from ...utils.log import log

STAGE_WIDTH = 42                                   # 단계 이름 뒤 점선까지의 너비. 가장 긴 이름(Enriching M-BOM (OWASP aibom-generator)) 뒤에 점 셋이 남는다


def stage(label: str, result: str = "") -> None:
    """단계 줄 하나. 단계 이름 뒤에 점선을 채우고 결과를 적는다."""
    dots = "." * max(3, STAGE_WIDTH - len(label))
    log(f"[sure-aibom] {label} {dots} {result}".rstrip())


def stage_failed(label: str, error: Exception) -> None:
    """실패한 단계 줄. 오류의 첫 줄을 단계 줄에 적고, 나머지 줄은 끝의 열 줄만 들여서 찍는다 (도구의 표준에러는 길다)."""
    first, *rest = str(error).splitlines() or [""]
    stage(label, f"failed: {first}")
    for line in [r for r in rest if r.strip()][-10:]:
        note(f"  {line}")


def note(text: str) -> None:
    """단계 줄에 딸린 줄 하나 (경고, 단계 줄 아래에 들여 쓰는 줄)."""
    log(f"[sure-aibom] {text}")
