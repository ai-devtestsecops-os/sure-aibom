"""명령 하나의 실행 흐름을 제어한다. 명령마다 파일 하나, 함수 하나다 (scan, validate). controller 가 부른다.
단계를 정한 순서로 부르고, 더 진행할 수 없으면 멈추고 (utils/exceptions.py 의 StopError), 결과를 돌려준다 (domain/result.py 의 Result).
BOM 과 스캔 대상의 내용은 다루지 않는다. engine, domain, utils 를 가져다 쓴다.

    scan_service.py       scan 의 실행 흐름
    validate_service.py   validate 의 실행 흐름
"""
