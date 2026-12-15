"""sure-aibom 을 아는 것 가운데 engine 바로 아래 파일들(syft.py, model.py 등)만 같이 쓰는 것을 모은다. 그 파일들은 서로 가져다 쓰지 않는다.

    hub.py               Hugging Face 허브 요청
    component.py         CycloneDX 문서의 버전, 컴포넌트를 알아보고 합치고 묶어 세는 상수와 짧은 함수
    files.py             스캔 대상의 파일을 훑거나 찾는 함수
    licenses.py          라이선스 값을 CycloneDX licenses[] 항목으로
    stage.py             scan 의 진행 줄 (단계 줄, 실패한 단계 줄, 단계 줄에 딸린 줄)
    schemas/             JSON 스키마 파일. engine/validation.py 가 BOM 을 검증할 때, licenses.py 가 SPDX 라이선스 id 목록을 볼 때 읽는다
"""
