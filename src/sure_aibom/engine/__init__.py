"""BOM 과 스캔 대상의 내용을 다룬다 (문서의 칸, 파일의 내용, 외부 도구와 허브의 응답). service 가 부른다.
scan 에서 부르는 함수는 자기 일을 마치며 단계 줄을 찍는다 (common/stage.py).
바로 아래 파일들은 서로 가져다 쓰지 않는다. 같이 쓰는 것은 common/ 에 둔다. domain 과 utils 를 가져다 쓴다.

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
    common/                    위 파일들만 같이 쓰는 것
"""
