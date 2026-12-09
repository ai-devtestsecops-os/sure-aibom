"""명령마다의 단계 순서. 명령마다 파일 하나, 함수 하나다 (scan, validate). controller 가 부른다.
engine 함수를 어떤 순서로 부르고, 단계 줄을 찍고, BOM 파일을 읽고 쓰고 (utils/json_file.py), 실패를 모아 돌려주는 것만 맡는다.
판단과 처리는 engine 에 둔다.
명령줄 인자를 받지 않는다. engine, domain, utils 를 가져다 쓴다.

    scan_service.py       scan 의 단계 순서
    validate_service.py   validate 의 흐름
"""
