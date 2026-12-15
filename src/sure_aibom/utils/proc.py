"""다른 프로그램 실행.

    run              프로그램 실행
    load_json_file   프로그램이 쓴 출력 JSON 파일 읽기

종료 코드가 0 이 아닌 것은 여기서 막지 않는다. 부른 쪽이 그 프로그램에 맞는 글로 RunnerError 를 던진다.
"""
import json
import os
import subprocess
from pathlib import Path

from .exceptions import RunnerError


def run(cmd: list[str], cwd: str | None = None, timeout: int = 1800, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    """프로그램을 돌려 종료 코드와 출력을 돌려준다. 작업 폴더가 없거나, 프로그램이 PATH 에 없거나, 시간을 넘기면 RunnerError 다.
        cmd       프로그램 이름과 인자
        cwd       작업 폴더. None 이면 지금 폴더
        timeout   기다릴 시간 (초)
        env       지금 환경에 더하거나 덮어쓸 환경 변수"""
    if cwd is not None and not Path(cwd).is_dir():
        raise RunnerError(f"working directory not found: {cwd}")
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False,
                              env={**os.environ, **env} if env else None)
    except FileNotFoundError as e:
        raise RunnerError(f"{cmd[0]} not found on PATH") from e
    except subprocess.TimeoutExpired as e:
        raise RunnerError(f"{cmd[0]} timed out after {timeout}s") from e


def load_json_file(path: Path, tool: str) -> dict:
    """프로그램이 쓴 출력 JSON 파일을 읽어 돌려준다. 파일이 없거나 비었거나 JSON 이 아니면 RunnerError 다. tool 은 오류 글에 적을 프로그램 이름이다."""
    if not path.exists() or path.stat().st_size == 0:
        raise RunnerError(f"{tool} produced no output file")
    try:
        with path.open(encoding="utf-8") as f:
            return json.load(f)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise RunnerError(f"{tool} produced an output file that is not valid JSON ({e})") from e
