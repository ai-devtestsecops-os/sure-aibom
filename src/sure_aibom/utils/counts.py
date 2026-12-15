"""수에 낱말 붙이기.

    plural   수에 낱말을 붙인 글 ("1 package", "3 packages")
"""
from __future__ import annotations


def plural(n: int, one: str, many: str | None = None) -> str:
    """수에 낱말을 붙인 글을 돌려준다. n 이 1 이면 one 을, 아니면 many 를 붙인다. many 를 주지 않으면 one 에 s 를 붙인 것이다."""
    return f"{n} {one if n == 1 else (many or one + 's')}"
