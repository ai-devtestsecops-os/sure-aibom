"""여러 층(cli.py, controller, service, engine)이 같이 쓰는 것을 모은다. 한 층에서만 쓰는 것은 그 층에 둔다.
여기 파일은 utils 밖의 sure-aibom 코드를 가져다 쓰지 않는다.

    formats.py          내보내는 형식과 spec
    exit_codes.py       명령들이 돌려주는 종료 코드
    exceptions.py       직접 만든 예외
    log.py              로그 줄과 단계 줄
    counts.py           단계 줄과 요약 줄에 개수를 적는 글 (수에 낱말 붙이기, 컴포넌트 묶어 세기)
    facts.py            CycloneDX 에 자리가 없어 메모리로만 들고 가는 값
    dataset_utils.py    데이터셋 컴포넌트를 알아보는 함수와 상수
    json_file.py        JSON 파일 읽기와 쓰기
"""
