"""명령 핸들러만 둔다. 명령마다 파일 하나, 함수 하나이고, service 의 함수와 하나씩 짝이다 (cmd_scan 과 scan, cmd_validate 와 validate).
cli.py 가 부른다. 명령줄만 보면 아는 것(옵션 조합)을 확인하고, 인자를 값으로 바꿔 짝인 service 함수를 부르고, 그 함수가 돌려준 종료 코드를 그대로 돌려준다.
service, domain, utils 만 가져다 쓴다 (engine 은 쓰지 않는다).

    scan_controller.py       scan 명령
    validate_controller.py   validate 명령
"""
