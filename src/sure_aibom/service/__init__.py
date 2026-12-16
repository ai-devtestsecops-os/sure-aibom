"""명령 하나의 처리 흐름을 제어한다.
작업의 실행 순서와 중단 조건, 반환할 결과를 정한다. 작업 자체는 수행하지 않는다.
service 파일 하나에는 service 함수 하나만 둔다. 모든 service 함수는 같은 Result 를 반환한다 (domain/result.py).
처리를 중단해야 하는 오류는 발견한 곳에서 StopError 로 던지고, service 함수에서만 받는다 (utils/exceptions.py).

    scan_service.py       scan 의 처리 흐름
    validate_service.py   validate 의 처리 흐름
"""
