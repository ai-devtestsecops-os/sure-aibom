"""명령줄과 service 를 분리한다. 명령마다 파일 하나, 함수 하나다 (cmd_scan, cmd_validate). cli.py 가 부른다.
받은 옵션을 service 의 함수에 넘기고, 돌려받은 결과를 결과 줄과 오류 줄로 찍고 종료 코드로 바꿔 돌려준다 (domain/result.py 의 Result).
service, domain, utils 를 가져다 쓴다.

    scan_controller.py       scan 명령 핸들러
    validate_controller.py   validate 명령 핸들러
    respond.py               Result 를 줄로 찍고 종료 코드로 바꾸기
"""
