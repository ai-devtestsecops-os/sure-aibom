"""스캔 대상의 파일 훑기와 찾기.

    SKIP_DIRS       훑을 때 건너뛰는 폴더
    is_inside       실제 위치가 대상 안인가
    find_file       대상 기준 경로의 실제 파일
    relative_path   대상 기준 상대 경로
    notebook_code   노트북(.ipynb)의 코드 셀을 이어 붙인 파이썬 소스
"""
from __future__ import annotations

import json
from pathlib import Path

# 훑을 때 건너뛰는 폴더 (설치된 의존성, 캐시, .git)
SKIP_DIRS = frozenset({"node_modules", ".git", "venv", ".venv", "site-packages", "dist-packages", "__pycache__"})


def is_inside(path: Path, root_resolved: Path) -> bool:
    """심볼릭 링크를 따라간 실제 위치가 대상 안인가. root_resolved 는 링크를 따라간 대상의 경로다."""
    try:
        return path.resolve().is_relative_to(root_resolved)
    except OSError:
        return False


def find_file(root: Path, root_resolved: Path, location: str) -> Path | None:
    """대상 기준 경로(cdxgen 이 쓰는 모양)의 실제 파일을 돌려준다. 파일이 없거나, 링크를 따라간 위치가 대상 밖이면 None 이다."""
    text = location.replace("\\", "/")
    candidates = [root / text.lstrip("/")]
    if Path(text).is_absolute():
        candidates.insert(0, Path(text))
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
            if resolved.is_file() and resolved.is_relative_to(root_resolved):
                return resolved
        except OSError:
            continue
    return None


def relative_path(path: Path, root: Path) -> str:
    """대상 기준 상대 경로를 돌려준다. 링크를 따라가지 않아서 대상 안의 이름이 그대로 나오고, 스캔한 머신의 경로는 나오지 않는다."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        rel = path.resolve().relative_to(root.resolve())
    return rel.as_posix() or "."


def notebook_code(text: str) -> str:
    """노트북(.ipynb)의 코드 셀을 이어 붙인 파이썬 소스를 돌려준다. `%magic` 줄과 `!shell` 줄은 파이썬이 아니라 뺀다."""
    cells = json.loads(text)["cells"]
    lines: list[str] = []
    for cell in cells:
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        source = cell.get("source") or []
        for line in (source if isinstance(source, list) else source.splitlines(True)):
            if not isinstance(line, str):
                continue
            lines.append("\n" if line.lstrip().startswith(("%", "!")) else line)
        if lines and not lines[-1].endswith("\n"):
            lines.append("\n")
    return "".join(lines)
