"""sure-aibom 이 정한 값과 자료형 가운데 두 층 이상이 가져다 쓰는(import) 것을 모은다. 한 층만 가져다 쓰는 것은 그 층에 둔다.
한 가지 내용을 다루는 파일 단위로 본다. 파일 안의 함수 하나가 한 층에서만 쓰여도, 그 파일의 내용에 속하면 같이 둔다 (예: formats.py 의 resolve_spec).
여기 파일은 domain 과 utils 밖의 sure-aibom 코드를 가져다 쓰지 않는다.

    formats.py       내보내는 형식과 spec
    exit_codes.py    명령들이 돌려주는 종료 코드
    result.py        service 의 명령 함수가 돌려주는 결과
    facts.py         CycloneDX 에 자리가 없어 메모리로만 들고 가는 값
    components.py    데이터셋 컴포넌트를 알아보는 함수와 상수, 컴포넌트 묶어 세기
"""
