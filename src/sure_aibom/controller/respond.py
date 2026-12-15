"""service 가 돌려준 Result 를 명령줄의 답으로 내보낸다. 명령 핸들러들이 같이 쓴다."""
from __future__ import annotations

from ..domain.exit_codes import EXIT_INVALID, EXIT_TOOL
from ..domain.result import ERROR, INVALID, OK, Result
from ..utils.log import log

EXIT_CODE = {OK: 0, INVALID: EXIT_INVALID, ERROR: EXIT_TOOL}   # Result.status → 종료 코드


def respond(result: Result) -> int:
    """Result 의 message 를 결과 줄로, errors 를 오류 줄로 찍고, status 를 종료 코드로 바꿔 돌려준다."""
    if result.message:
        log(f"[sure-aibom] {result.message}")
    for error in result.errors:
        log(f"[sure-aibom] error: {error}")
    return EXIT_CODE[result.status]
