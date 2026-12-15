"""직접 만든 예외.

    StopError              명령을 더 진행할 수 없는 문제. 문제를 찾은 곳이 던지고, service 가 받아 그 이유를 결과에 담아 끝낸다
    RunnerError            외부 프로그램 실패. engine 의 단계 함수가 받아 실패한 단계 줄로 찍고, 명령은 이어 간다
    ImageExtractionError   이미지 tar 를 풀지 못함. 위와 같이 단계 실패다
"""


class StopError(Exception):
    """명령을 더 진행할 수 없는 문제. reasons 는 그 이유들이고, 이유마다 오류 줄 하나가 된다.
    받는 곳은 service 의 scan 과 validate 다 (service/scan_service.py, service/validate_service.py). 던지는 곳은 일곱이다.
        domain/formats.py         resolve_spec      준 spec 이 그 형식의 것이 아닐 때
        engine/target.py          check_target      경로로 준 대상이 없을 때
        engine/dataset.py         check_data_args   --data 값의 꼴이 틀렸거나, 로컬 경로가 없거나, 허브 데이터셋의 리비전이 허브에 없을 때
        engine/validation.py      detect_format     문서가 CycloneDX 도 SPDX 도 아닐 때
        utils/json_file.py        read_json         파일을 열지 못하거나, UTF-8 이 아니거나, JSON 이 아닐 때
        utils/json_file.py        write_json        파일에 쓰지 못할 때 (권한이 없거나 그 이름의 폴더가 있을 때)
        service/scan_service.py   scan              syft 와 cdxgen 이 둘 다 문서를 내지 못했을 때"""

    def __init__(self, *reasons: str) -> None:
        """reasons 는 더 진행할 수 없는 이유들이다."""
        super().__init__("; ".join(reasons))
        self.reasons = list(reasons)


class RunnerError(RuntimeError):
    """외부 프로그램 실패. 받는 곳은 그 단계의 함수다 (generate_sbom, generate_mbom, pull_image, enrich_with_owasp_aibom_generator). 던지는 곳은 여덟이다.
        utils/proc.py                     run                          작업 폴더가 없거나, 프로그램이 PATH 에 없거나, 시간을 넘겼을 때
        utils/proc.py                     load_json_file               프로그램이 출력 파일을 내지 않았거나, 그 파일이 JSON 이 아닐 때
        engine/syft.py                    _run_syft                    syft 가 0 이 아닌 코드로 끝났을 때
        engine/cdxgen.py                  _run_cdxgen                  cdxgen 이 0 이 아닌 코드로 끝났을 때
        engine/container_tools.py         _pull                        docker, podman, crane 이 하나도 없거나, 있는 것이 모두 실패했을 때
        engine/container_tools.py         _pull_with                   도구가 tar 를 내지 않았을 때
        engine/container_tools.py         _check                       도구가 0 이 아닌 코드로 끝났을 때
        engine/owasp_aibom_generator.py   _run_owasp_aibom_generator   AIBOM_GENERATOR_DIR 가 없거나, aibom-generator 가 0 이 아닌 코드로 끝났을 때"""


class ImageExtractionError(RuntimeError):
    """이미지 tar 를 풀지 못함. 받는 곳은 unpack_image 다. 던지는 곳은 넷이고 모두 engine/image_tar.py 다.
        _extract_layers   레이어가 빠졌거나, zstd 로 압축한 레이어거나, tar 를 읽다가 오류가 났을 때
        _layers_of        manifest.json 에 이미지가 없거나, manifest.json 도 index.json 도 없을 때 (이미지 tar 가 아니다)
        _resolve_index    index.json 에 이미지가 없을 때
        _json             목차 파일이 빠졌거나 JSON 이 아닐 때"""
