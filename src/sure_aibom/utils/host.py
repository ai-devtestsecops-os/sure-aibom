"""이 머신의 CPU 종류.

    host_arch   컨테이너 이미지가 쓰는 이름으로 적은 CPU 종류 (amd64, arm64)
"""
from __future__ import annotations

import platform

# 파이썬이 알려 주는 CPU 이름 → 컨테이너 이미지가 쓰는 이름
ARCH_BY_MACHINE = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}


def host_arch() -> str:
    """이 머신의 CPU 종류를 컨테이너 이미지가 쓰는 이름으로 돌려준다. 표에 없는 CPU 는 파이썬이 알려 주는 이름 그대로다."""
    machine = platform.machine().lower()
    return ARCH_BY_MACHINE.get(machine, machine)
