"""service 가 돌려준 Result 를 명령줄의 답으로 내보낸다. 명령 핸들러들이 같이 쓴다.
환경 변수 SURE_AIBOM_DEBUG 가 있으면 예상하지 못한 오류의 traceback 도 찍는다."""
from __future__ import annotations

import os

from ..domain.exit_codes import EXIT_INVALID, EXIT_TOOL, EXIT_UNEXPECTED
from ..domain.result import ERROR, INVALID, OK, UNEXPECTED, Result
from ..utils.log import log

EXIT_CODE = {OK: 0, INVALID: EXIT_INVALID, ERROR: EXIT_TOOL, UNEXPECTED: EXIT_UNEXPECTED}   # Result.status → 종료 코드
DEBUG_ENV = "SURE_AIBOM_DEBUG"                                                              # traceback 도 찍게 하는 환경 변수의 이름


def respond(result: Result) -> int:
    """Result 의 message 를 결과 줄로, errors 를 오류 줄로 찍고, status 를 종료 코드로 바꿔 돌려준다. DEBUG_ENV 가 있으면 trace 도 찍는다."""
    if result.message:
        log(f"[sure-aibom] {result.message}")
    for error in result.errors:
        log(f"[sure-aibom] error: {error}")
    if result.trace and os.environ.get(DEBUG_ENV):
        log(result.trace.rstrip())
    return EXIT_CODE[result.status]
