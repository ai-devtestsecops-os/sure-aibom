"""JSON 파일 읽기와 쓰기. service 가 BOM 파일을 읽고 쓸 때 쓴다.

    read_json    파일을 읽어 (읽은 값, None) 을 돌려준다. 읽지 못하면 (None, 오류 문구)
    write_json   값을 파일에 쓰고 None 을 돌려준다. 쓰지 못하면 오류 문구. 경로를 주지 않으면 표준출력에 쓴다
"""
from __future__ import annotations

import json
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
    돌려주는 것은 None 이고, 파일에 쓰지 못하면 (권한이 없거나 그 이름의 폴더가 있으면) 오류 문구다."""
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if not path:
        sys.stdout.write(text)
        return None
    try:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        return None
    except OSError as e:
        return f"cannot write {path} ({e})"
