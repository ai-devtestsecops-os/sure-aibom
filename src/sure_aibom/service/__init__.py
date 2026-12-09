"""명령마다의 단계 순서. 명령마다 파일 하나, 함수 하나다 (scan, validate). controller 가 부른다.
engine 함수를 어떤 순서로 부르고, 그 명령의 줄(시작 줄, 단계 줄, 경고 줄, 결과 줄, 오류 줄)을 찍고, BOM 파일을 읽고 쓰고 (utils/json_file.py),
어떻게 끝났는지를 종료 코드로 돌려주는 것만 맡는다 (domain/exit_codes.py).
판단과 처리는 engine 에 둔다. 문서 안을 들여다보지 않고, 단계의 결과(report)는 engine 이 만든 글을 받아 찍거나 다음 단계에 넘기기만 한다.
명령줄 인자를 받지 않는다. engine, domain, utils 를 가져다 쓴다.

    scan_service.py       scan 의 단계 순서
    validate_service.py   validate 의 흐름
"""
