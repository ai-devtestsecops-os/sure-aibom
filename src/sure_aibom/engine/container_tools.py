"""이미지 이름으로 준 이미지를 tar 로 받는다.

    pull_image   이미지 받기

docker, podman, crane 가운데 PATH 에 있는 것을 이 순서로 쓴다.
    docker, podman   데몬에 있는 이미지를 save 한다. 없으면 pull 한 뒤 save 한다
    crane            레지스트리에서 이 머신의 CPU 종류에 맞는 이미지를 받는다
"""
from __future__ import annotations

import shutil
from pathlib import Path

from ..utils.exceptions import RunnerError
from ..utils.host import host_arch
from ..utils.paths import is_archive
from ..utils.proc import run
from .common.stage import stage, stage_failed

PULL_TOOLS = ("docker", "podman", "crane")           # 이미지를 받는 도구. 앞의 것부터 쓴다


def pull_image(target: str, workdir: Path, failed: list[str]) -> str | None:
    """이미지를 tar 로 받고 단계 줄을 찍는다. 돌려주는 것은 대상에 따라 다르다.
        이미지 이름             받은 tar 의 경로. 받지 못하면 실패한 단계 줄을 찍고, failed 에 "pulling image" 를 적고, None 을 돌려준다
        디렉터리, 이미지 tar    대상 그대로 (받을 것이 없다)"""
    if Path(target).is_dir() or is_archive(target):
        return target
    try:
        tar_path, tool = _pull(target, workdir)
    except RunnerError as e:
        stage_failed("Pulling image", e)
        failed.append("pulling image")
        return None
    stage(f"Pulling image ({tool})", "done")
    return str(tar_path)


def _pull(ref: str, workdir: Path) -> tuple[Path, str]:
    """이미지를 workdir/image.tar 로 받아 (tar 의 경로, 쓴 도구) 를 돌려준다. 도구 하나가 실패하면 다음 것을 쓴다.
    쓸 도구가 없거나 모두 실패하면 RunnerError 다."""
    tools = [t for t in PULL_TOOLS if shutil.which(t)]
    if not tools:
        raise RunnerError(f"docker, podman or crane is needed to fetch {ref} (or pass the image as a .tar)")
    tar_path = workdir / "image.tar"
    errors: list[str] = []
    for tool in tools:
        try:
            _pull_with(tool, ref, tar_path)
            return tar_path, tool
        except RunnerError as e:
            errors.append(f"{tool}: {e}")
    raise RunnerError("\n".join([f"could not fetch {ref}", *errors]))


def _pull_with(tool: str, ref: str, tar_path: Path) -> None:
    """도구 하나로 이미지를 tar_path 에 받는다 (머리 설명). 받지 못하면 RunnerError 다."""
    if tool == "crane":
        _check(run(["crane", "pull", "--platform", f"linux/{host_arch()}", ref, str(tar_path)]), "crane pull")
    else:
        save = [tool, "image", "save", "-o", str(tar_path), ref]
        if run(save).returncode != 0:                        # 데몬에 없으면 pull 한 뒤 다시 save 한다
            _check(run([tool, "pull", ref]), f"{tool} pull")
            _check(run(save), f"{tool} image save")
    if not tar_path.exists() or tar_path.stat().st_size == 0:
        raise RunnerError(f"{tool} produced no tar")


def _check(proc, what: str) -> None:
    """실행한 명령이 실패했으면 RunnerError 다. what 은 오류 글에 적을 명령 이름이다 (예: docker pull)."""
    if proc.returncode != 0:
        lines = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise RunnerError(f"{what} exited with {proc.returncode}" + (f": {lines[-1].strip()}" if lines else ""))
