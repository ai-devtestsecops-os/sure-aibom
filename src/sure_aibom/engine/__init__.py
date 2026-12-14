"""이 도구가 다루는 대상(스캔 대상, BOM 문서, 모델, 데이터셋, 허브)에 대한 판단과 처리. service 만 부른다.
단계 함수가 아니어도 이 도구의 일을 아는 함수는 여기 둔다 (예: target.py 의 check_target). 파일은 다루는 대상이나 외부 도구 하나로 묶는다.
scan 의 단계 함수는 자기 단계를 마치며 단계 줄과 경고 줄을 찍는다 (common/stage.py). 거기 적을 글도 그 단계의 파일이 만든다. 요약 줄에 적을 글은 merge.py 가 만든다.
바로 아래 파일들은 서로 가져다 쓰지 않는다. 같이 쓰는 것 가운데 sure-aibom 을 아는 것은 common/ 에, 모르는 것은 utils 에 둔다.
domain 과 utils 를 가져다 쓴다.

    target.py                  스캔 대상이 무엇인지 가린다 (디렉터리, 이미지 .tar, 이미지 이름)
    syft.py                    syft 로 S-BOM
    container_tools.py         이미지 이름을 .tar 로 받는다 (docker, podman, crane)
    image_tar.py               이미지 .tar 를 디렉터리로 푼다
    cdxgen.py                  cdxgen 으로 M-BOM
    ai_service.py              코드가 부르는 AI 서비스
    model.py                   M-BOM 보강 (로컬 모델 파일, Hub API)
    owasp_aibom_generator.py   M-BOM 보강 (OWASP aibom-generator)
    dataset.py                 D-BOM
    merge.py                   문서 병합
    form.py                    규제 필드
    spdx.py                    SPDX 3.0.1 로 변환
    validation.py              BOM 문서를 스키마로 검증
    common/                    위 파일들만 같이 쓰는 것 가운데 sure-aibom 을 아는 것
"""
