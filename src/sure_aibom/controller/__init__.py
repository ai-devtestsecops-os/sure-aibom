"""명령 핸들러를 둔다. 명령마다 파일 하나, 함수 하나이고, service 의 함수와 하나씩 짝이다 (cmd_scan 과 scan, cmd_validate 와 validate).
cli.py 가 부른다. 받은 옵션을 짝인 service 함수에 넘기고 (경로 옵션은 맨 앞의 ~ 를 펼쳐서. utils/paths.py), 그 함수가 돌려준 결과(domain/result.py 의 Result)를 결과 줄과 오류 줄로 찍고 종료 코드로 바꿔 돌려준다.
service, domain, utils 만 가져다 쓴다 (engine 은 쓰지 않는다).

    scan_controller.py       scan 명령
    validate_controller.py   validate 명령
    respond.py               Result 를 줄로 찍고 종료 코드로 바꾸기 (핸들러들이 같이 쓴다)
"""
