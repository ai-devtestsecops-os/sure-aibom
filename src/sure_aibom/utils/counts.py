"""수에 낱말 붙이기. service(단계 줄)와 engine(단계 결과 문구, 끝의 Wrote 줄)이 같이 쓴다.

    plural   수에 낱말을 붙인다. 1 이면 단수, 아니면 복수형으로 ("1 package", "3 packages")
"""
from __future__ import annotations


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"
