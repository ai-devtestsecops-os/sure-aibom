"""명령들이 돌려주는 종료 코드. controller 가 service 의 결과를 이 코드로 바꿔 돌려주고 (controller/respond.py), cli.py 가 도움말에 적는다.
0 은 성공이고, 1 은 파이썬이 처리 못 한 예외로 죽을 때 내므로 비워 둔다."""

EXIT_TOOL = 2      # 실행 오류 (잘못된 인자·입력, 도구 없음·실패)
EXIT_INVALID = 3   # 스키마 불일치
