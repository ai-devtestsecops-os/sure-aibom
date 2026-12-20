"""개수의 단수·복수 표기.

    plural   개수를 단수·복수에 맞춰 적은 글 ("1 package", "3 packages")
"""
from __future__ import annotations


def plural(n: int, one: str, many: str | None = None) -> str:
    """개수를 단수·복수에 맞춰 적은 글을 돌려준다. n 이 1 이면 one 을, 아니면 many 를 붙인다. many 를 주지 않으면 one 에 s 를 붙인 것이다."""
    return f"{n} {one if n == 1 else (many or one + 's')}"
