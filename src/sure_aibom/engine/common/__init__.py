"""engine 의 작업들이 공유하는 상수와 함수를 둔다. 같은 코드가 여러 작업에 반복되지 않도록 한 곳에 둔다.

    hub.py         Hugging Face 허브 요청
    component.py   CycloneDX 컴포넌트를 알아보고, 합치고, 묶어 세는 상수와 함수
    files.py       스캔 대상의 파일 훑기와 찾기
    licenses.py    라이선스 값을 CycloneDX licenses[] 항목으로 바꾸기
    stage.py       scan 의 진행 줄 찍기
    schemas/       JSON 스키마 파일 (BOM 을 검증할 스키마, SPDX 라이선스 id 목록)
"""
