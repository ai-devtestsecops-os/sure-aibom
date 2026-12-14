"""스캔 대상이 무엇인지 가린다. 대상은 디렉터리, 이미지 .tar, 이미지 이름 가운데 하나다.

    check_target   경로로 준 대상이 없으면 StopError. scan 이 도구를 돌리기 전에 부른다
    is_archive     이미지 .tar 인가. 아니면(이미지 이름이면) container_tools.py 가 먼저 .tar 로 받는다
    scan_root      대상의 (이름, 종류). merge.py 가 이것으로 문서의 루트 컴포넌트를 만든다

디렉터리인지는 service 가 Path(target).is_dir() 로 본다.
"""
from __future__ import annotations

import re
from pathlib import Path

from ..utils.exceptions import StopError

ARCHIVE_SUFFIXES = (".tar", ".tar.gz", ".tgz")
_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


def check_target(target: str) -> None:
    """경로로 준 대상이 없으면 StopError. 이미지 이름은 받아 봐야 알므로 여기서 보지 않는다."""
    if _looks_like_path(target) and not Path(target).exists():
        raise StopError(f"target not found: {target}")


def is_archive(target: str) -> bool:
    return target.lower().endswith(ARCHIVE_SUFFIXES)


def scan_root(target: str, image_name: str | None = None) -> tuple[str, str]:
    """스캔 대상의 (이름, 종류). 디렉터리는 마지막 경로 이름. 이미지는 tar 에 적힌 이름(aiapp:demo)이 있으면 그것,
    없으면 .tar 는 파일 이름, 이미지 참조는 준 그대로."""
    path = Path(target)
    if path.is_dir():
        return (path.resolve().name or target, "directory")
    return (image_name or (path.name if is_archive(target) else target), "image")


def _looks_like_path(target: str) -> bool:
    """이미지 참조가 아니라 파일 경로로 준 것인가. 이미지 이름도 / 를 담으므로(ghcr.io/org/img) 앞머리와 .tar 로만 가른다."""
    return target.startswith(("/", "./", "../", "~")) or bool(_DRIVE.match(target)) or is_archive(target)
