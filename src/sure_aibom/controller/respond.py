"""service 가 돌려준 Result 를 명령줄의 답으로 내보낸다. 명령 핸들러들이 같이 쓴다."""
from __future__ import annotations

from ..domain.exit_codes import EXIT_INVALID, EXIT_TOOL
from ..domain.result import ERROR, INVALID, OK, Result
from ..utils.log import log

EXIT_CODE = {OK: 0, INVALID: EXIT_INVALID, ERROR: EXIT_TOOL}   # Result.status → 종료 코드


def respond(result: Result) -> int:
    """결과 줄과 오류 줄을 찍고, 종료 코드를 돌려준다. 결과 줄이 먼저다 (모자란 BOM 은 Wrote 줄 뒤에 그 이유가 온다)."""
    if result.message:
        log(f"[sure-aibom] {result.message}")
    for error in result.errors:
        log(f"[sure-aibom] error: {error}")
    return EXIT_CODE[result.status]
