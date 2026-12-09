"""JSON 파일 읽기와 쓰기. service 가 BOM 파일을 읽고 쓸 때 쓴다.

    read_json    파일을 읽어 (읽은 값, None) 을 돌려준다. 읽지 못하면 (None, 오류 문구)
    write_json   값을 파일에 쓰고 None 을 돌려준다. 쓰지 못하면 오류 문구. 경로를 주지 않으면 표준출력에 쓴다
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def read_json(path: str) -> tuple[object, str | None]:
    """JSON 파일을 읽는다. 돌려주는 것은 (읽은 값, None) 이고, 파일을 열지 못하거나 UTF-8 이 아니거나 JSON 이 아니면 (None, 오류 문구) 다."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        return None, f"cannot read {path} ({e})"


def write_json(value: object, path: str | None) -> str | None:
    """값을 들여쓴 JSON 으로 쓴다. path 를 주면 그 파일에 쓰고 (없는 폴더는 만든다), 주지 않으면 표준출력에 쓴다.
    돌려주는 것은 None 이고, 파일에 쓰지 못하면 (권한이 없거나 그 이름의 폴더가 있으면) 오류 문구다.
    표준출력을 받는 쪽이 먼저 닫혔으면 (`… | head`) 남은 것을 버리고 None 을 돌려준다."""
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if not path:
        try:
            sys.stdout.write(text)
            sys.stdout.flush()                            # 버퍼에 남는 작은 출력도 여기서 내보낸다. 받는 쪽이 닫혔는지 여기서 안다
        except BrokenPipeError:
            # 닫힌 파이프 자리에 /dev/null 을 이어 둔다. 끝날 때 Python 이 표준출력에 남은 것을 내보내다 같은 오류를 내지 않는다
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
            os.close(devnull)
        return None
    try:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        return None
    except OSError as e:
        return f"cannot write {path} ({e})"
