"""service 의 함수들이 돌려주는 결과. 어느 service 함수든 같은 것을 쓴다.
controller 가 받아 명령줄의 답으로 내보낸다 (controller/respond.py)."""
from __future__ import annotations

from dataclasses import dataclass, field

OK = "ok"                   # 성공 (scan: BOM 을 빠짐없이 씀. validate: 문서가 스키마에 맞음)
INVALID = "invalid"         # 스키마 불일치 (validate 만: 문서가 스키마에 어긋남)
ERROR = "error"             # 실패 (scan: 없는 대상, 도구 실패, 불완전한 BOM. validate: 읽지 못한 파일, 형식에 없는 spec)
UNEXPECTED = "unexpected"   # 예상하지 못한 오류 (service 함수 안에서 난, StopError 가 아닌 예외)


@dataclass
class Result:
    """service 의 함수 하나가 돌려주는 결과."""
    status: str                                       # 종료 상태 (OK, INVALID, ERROR, UNEXPECTED 가운데 하나)
    message: str = ""                                 # 결과 글 한 줄 (scan: Wrote ... validate: Valid against ..., Invalid against ...)
    errors: list[str] = field(default_factory=list)   # 실패 이유 목록 (예: target not found: ..., cdxgen failed, so the BOM is incomplete). status 가 ERROR, UNEXPECTED 일 때만 있음
    trace: str = ""                                   # 예상하지 못한 오류의 traceback. status 가 UNEXPECTED 일 때만 있음
