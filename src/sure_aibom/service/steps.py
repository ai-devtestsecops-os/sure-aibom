"""scan 의 진행 줄. 단계를 돌리고 단계 줄을 찍고, 실패한 단계를 적어 둔다. service/scan_service.py 의 scan 이 쓴다.

    [sure-aibom] Generating S-BOM (syft) ................... 12 libraries      단계 줄 (line, run)
    [sure-aibom] Generating M-BOM (cdxgen) ................. failed: ...       실패한 단계 줄 (run). 오류의 나머지 줄은 그 아래에 들여서 찍는다
    [sure-aibom] warning: ...                                                  그 밖의 줄 (say)
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from ..utils.exceptions import ImageExtractionError, RunnerError
from ..utils.log import log

STAGE_WIDTH = 42                                   # 단계 이름 뒤 점선까지의 너비. 가장 긴 이름(Enriching M-BOM (OWASP aibom-generator)) 뒤에 점 셋이 남는다


class Steps:
    """scan 한 번의 진행 줄을 찍고, 실패한 단계를 모은다."""

    def __init__(self) -> None:
        self.failed: list[str] = []                # 실패한 단계 이름 (syft, pulling image, unpacking image, cdxgen)

    def run(self, label: str, name: str, step: Callable, *args, text: Callable[[object], str], label_of: Callable[[object], str] | None = None):
        """단계 함수 step(*args) 을 돌리고, 돌려받은 값으로 단계 줄을 찍고, 그 값을 돌려준다. 줄에 적는 글은 text(값) 이고,
        단계 이름이 값에 따라 달라지면 label_of(값) 을 이름으로 쓴다. 단계가 실패하면(RunnerError, ImageExtractionError) 멈추지 않고
        실패한 단계 줄을 찍고, name 을 failed 에 적고, None 을 돌려준다."""
        try:
            value = step(*args)
        except (RunnerError, ImageExtractionError) as e:
            # 오류의 첫 줄을 단계 줄에 적고, 나머지 줄은 끝의 열 줄만 들여서 찍는다 (도구의 표준에러는 길다)
            first, *rest = str(e).splitlines() or [""]
            self.line(label, f"failed: {first}")
            self.say([r for r in rest if r.strip()][-10:], prefix="  ")
            self.failed.append(name)
            return None
        self.line(label_of(value) if label_of else label, text(value))
        return value

    def line(self, label: str, result: str = "") -> None:
        """단계 줄 하나. 단계 이름 뒤에 점선을 채우고 결과를 적는다."""
        dots = "." * max(3, STAGE_WIDTH - len(label))
        log(f"[sure-aibom] {label} {dots} {result}".rstrip())

    def say(self, lines: str | Iterable[str], prefix: str = "") -> None:
        """단계 줄이 아닌 줄. 글 하나나 여러 줄을 받아 줄마다 prefix 를 붙여 찍는다 (시작 줄, 경고 줄, 단계 줄 아래에 들여 쓰는 줄)."""
        for text in [lines] if isinstance(lines, str) else lines:
            log(f"[sure-aibom] {prefix}{text}")
