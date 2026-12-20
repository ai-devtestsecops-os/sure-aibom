"""명령을 service 에 전달하고, 돌려받은 결과로 응답한다.
핸들러는 옵션 값을 service 에 전달하고, 반환된 결과를 출력과 종료 코드로 바꾼다. 그래서 service 는 명령줄에 의존하지 않는다.
핸들러 파일 하나에는 핸들러 하나만 둔다. 핸들러 하나는 service 함수 하나와 대응한다 (cmd_scan → scan, cmd_validate → validate).

    scan_controller.py       scan 명령 핸들러
    validate_controller.py   validate 명령 핸들러
    respond.py               Result 를 줄로 찍고 종료 코드로 바꾸기
"""
