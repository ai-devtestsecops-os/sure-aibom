"""sure-aibom 이 정한 것 가운데 두 층 이상이 같이 쓰는 것을 모은다. 한 층만 쓰는 것은 그 층에 둔다.
한 가지 내용을 다루는 파일 단위로 본다. 파일 안의 함수 하나가 한 층에서만 쓰여도, 그 파일의 내용에 속하면 같이 둔다 (예: formats.py 의 resolve_spec).
utils 를 가져다 쓴다.

    formats.py      BOM 의 형식과 spec 에 대한 정의
    exit_codes.py   명령이 돌려주는 종료 코드
    result.py       service 의 함수들이 돌려주는 결과
    facts.py        CycloneDX 문서에 자리가 없어 메모리로만 들고 가는 값
"""
