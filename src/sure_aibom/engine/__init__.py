"""처리 흐름을 이루는 sure-aibom 고유의 작업을 수행한다.
도구의 핵심 기능을 구현한다. 각 작업은 전달받은 값만으로 수행되며, 명령줄이나 실행 순서에 의존하지 않는다.
바로 아래의 파일은 서로 가져다 쓰지 않는다. 공유하는 것은 common/ 에 둔다.

    spec.py                    쓸 spec 정하기
    target.py                  스캔 대상에 대한 확인과 이름
    syft.py                    S-BOM 생성 (syft)
    container_tools.py         이미지 받기 (docker, podman, crane)
    image_tar.py               이미지 풀기
    cdxgen.py                  M-BOM 생성 (cdxgen)
    ai_service.py              AI 서비스 수정
    model.py                   M-BOM 보강 (로컬 모델 파일, Hub API)
    owasp_aibom_generator.py   M-BOM 보강 (OWASP aibom-generator)
    dataset.py                 D-BOM 생성
    merge.py                   병합
    form.py                    규제 필드
    spdx.py                    SPDX 변환
    validation.py              스키마 검증
    common/                    위 파일들이 공유하는 상수와 함수, 클래스
"""
