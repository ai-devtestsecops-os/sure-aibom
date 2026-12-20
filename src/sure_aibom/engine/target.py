"""스캔 대상에 대한 확인과 이름. 대상은 디렉터리, 이미지 tar, 이미지 이름 가운데 하나다.

    check_target   경로로 준 대상이 있는지 확인
    scan_root      대상의 이름과 종류
"""
from __future__ import annotations

import re
from pathlib import Path

from ..utils.exceptions import StopError
from ..utils.paths import is_archive

_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")   # 윈도우 드라이브 경로의 앞머리 (C:\, D:/)


def check_target(target: str) -> None:
    """경로로 준 대상이 없으면 StopError 다. 경로로 보이지 않는 대상은 이미지 이름일 수 있어 확인하지 않는다."""
    if _looks_like_path(target) and not Path(target).exists():
        raise StopError(f"target not found: {target}")


def scan_root(target: str, image_name: str | None = None) -> tuple[str, str]:
    """대상의 (이름, 종류)를 돌려준다.
        디렉터리   (폴더 이름, "directory")
        이미지     (image_name, "image"). image_name 은 tar 에 적힌 이름이다 (예: aiapp:demo).
                   None 이면 준 대상이 tar 일 때는 그 파일 이름을, 이미지 이름일 때는 그것을 그대로 쓴다"""
    path = Path(target)
    if path.is_dir():
        return (path.resolve().name or target, "directory")
    return (image_name or (path.name if is_archive(target) else target), "image")


def _looks_like_path(target: str) -> bool:
    """경로로 보이는 대상인가 (/, ./, ../, ~, 드라이브 문자로 시작하거나 tar 파일 이름)."""
    return target.startswith(("/", "./", "../", "~")) or bool(_DRIVE.match(target)) or is_archive(target)
