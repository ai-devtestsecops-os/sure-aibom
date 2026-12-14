"""service 의 명령 함수가 돌려주는 결과. 명령이 달라도 모양은 이 하나다 (scan, validate).
controller 가 받아 그 입구의 답으로 내보낸다. 명령줄이면 controller/respond.py 가 줄로 찍고 종료 코드로 바꾼다."""
from __future__ import annotations

from dataclasses import dataclass, field

OK = "ok"             # 끝까지 했다 (scan 은 BOM 을 모자람 없이 썼고, validate 는 문서가 스키마에 맞다)
INVALID = "invalid"   # 검증했고 문서가 스키마에 어긋난다 (validate 만)
ERROR = "error"       # 하지 못했거나 모자라게 했다 (입력 오류, 도구 실패, 파일을 읽거나 쓰지 못함, 모자란 BOM)


@dataclass
class Result:
    status: str                                       # 어떻게 끝났는가. OK, INVALID, ERROR 가운데 하나
    message: str = ""                                 # 결과를 알리는 글 한 줄 (scan 의 Wrote ..., validate 의 Valid·Invalid against ...). 알릴 결과가 없으면 빈 글
    errors: list[str] = field(default_factory=list)   # 하지 못했거나 모자란 이유. status 가 ERROR 일 때만 있다
