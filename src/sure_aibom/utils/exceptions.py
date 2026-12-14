"""직접 만든 예외.

    StopError              명령을 더 진행할 수 없는 문제. 문제를 찾은 곳이 던지고, service 가 받아 그 이유를 결과에 담아 끝낸다
    RunnerError            외부 프로그램 실패. engine 의 단계 함수가 받아 실패한 단계 줄로 찍고, 명령은 이어 간다
    ImageExtractionError   이미지 tar 를 풀지 못함. 위와 같이 단계 실패다
"""


class StopError(Exception):
    """명령을 더 진행할 수 없는 문제. reasons 는 그 이유들이고, 이유마다 오류 줄 하나가 된다.
    준 spec 이 그 형식의 것이 아니거나(domain/formats.py), 대상이나 --data 값이 틀렸거나(engine/target.py, engine/dataset.py),
    파일을 읽거나 쓰지 못하면(utils/json_file.py) 던진다."""

    def __init__(self, *reasons: str) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = list(reasons)


class RunnerError(RuntimeError):
    """외부 프로그램 실패. 프로그램이 없거나, 시간을 넘기거나, 0 이 아닌 코드로 끝나거나, 출력이 없으면 도구를 돌리는 engine 파일(syft.py, cdxgen.py, container_tools.py, owasp_aibom_generator.py)이 던진다."""


class ImageExtractionError(RuntimeError):
    """이미지 tar 를 풀지 못함. 이미지 tar 가 아니거나, 목차나 레이어가 빠졌거나, zstd 레이어처럼 지원하지 않으면 engine/image_tar.py 가 던진다."""
