# SURE AI-BOM Generator

AI 규제·표준 요구사항을 반영한 AI-BOM 자동 생성 프로그램 (Compliance-Aware AI-BOM Generation Tool)

sure-aibom 은 디렉터리와 컨테이너 이미지를 스캔해 AI-BOM(D/M/S-BOM) 을 CycloneDX 또는 SPDX 문서 하나로 내는 CLI 도구다.
사용법과 동작 설명은 [문서 사이트](https://ai-devtestsecops-os.github.io/sure-aibom/)에 있다.

## 파이프라인

### sure-aibom scan

| 작업              | 도구                                  | 커맨드                                                                                             |
| ----------------- | ------------------------------------- | -------------------------------------------------------------------------------------------------- |
| S-BOM 생성        | syft                                  | `SYFT_COMPLIANCE_MISSING_VERSION=keep syft <target> --select-catalogers -ai -o cyclonedx-json@1.7` |
| M-BOM 생성        | cdxgen                                | `cdxgen <target> -t ai --spec-version 1.7 --no-install-deps`                                       |
| M-BOM 보강        | **sure-aibom**, OWASP aibom-generator | `python -m src.cli <owner/model>`                                                                  |
| D-BOM 생성        | **sure-aibom**                        | `sure-aibom scan --data <path> \| hf://datasets/<id>`                                              |
| BOM 병합          | **sure-aibom**                        |                                                                                                    |
| 규제 필드 배치    | **sure-aibom**                        | `sure-aibom scan --spec 1.7 \| v0.6 \| 3.0.1`                                                      |
| SPDX 변환 (선택)  | **sure-aibom**                        | `sure-aibom scan --format spdx`                                                                    |

### sure-aibom validate

| 작업        | 도구           | 커맨드                                            |
| ----------- | -------------- | ------------------------------------------------- |
| 스키마 검증 | **sure-aibom** | `sure-aibom validate --spec 1.7 \| v0.6 \| 3.0.1` |

## 주요 기능

- 오픈소스 도구 활용: S-BOM 은 syft, M-BOM 은 cdxgen 으로 생성. 허브 모델은 Hub API 와 OWASP aibom-generator 로 보강하고, sure-aibom 이 정리해 하나로 병합
- D-BOM 생성: 코드와 모델 카드에서 찾거나 `--data hf://datasets/<id>` 로 지정한 HuggingFace 데이터셋은 허브 API 로, `--data` 로 지정한 로컬 데이터는 파일을 직접 읽어 데이터셋 컴포넌트 구성
- 규제 필드 추가: EU AI Act, ISO/IEC 42001, NIST AI RMF 가 요구하는 필드를 모델과 데이터셋에 기재
- 출력과 검증: CycloneDX 1.7, SPDX 3.0.1 또는 AI-BOM v0.6 (CycloneDX·SPDX) 으로 출력하고 같은 스키마로 검증

## 설치

```bash
# 저장소를 받아 환경 세팅 및 sure-aibom 설치 (conda 예시)
git clone https://github.com/ai-devtestsecops-os/sure-aibom
conda env create -f sure-aibom/environment.yml
conda activate sure-aibom
pip install ./sure-aibom

# OWASP aibom-generator (커밋 9b8056a)
git clone https://github.com/GenAI-Security-Project/aibom-generator
git -C aibom-generator checkout 9b8056a66c03d4f6cf707059b83b21f97923c27b
pip install -r aibom-generator/requirements.txt

# aibom-generator 경로를 환경변수에 저장하고, 환경을 다시 켜서 반영
conda env config vars set AIBOM_GENERATOR_DIR=$PWD/aibom-generator
conda deactivate
conda activate sure-aibom
```

## 사용

```
   _____ __  ______  ______   ___    ________  ____  __  ___
  / ___// / / / __ \/ ____/  /   |  /  _/ __ )/ __ \/  |/  /
  \__ \/ / / / /_/ / __/    / /| |  / // __  / / / / /|_/ /
 ___/ / /_/ / _, _/ /___   / ___ |_/ // /_/ / /_/ / /  / /
/____/\____/_/ |_/_____/  /_/  |_/___/_____/\____/_/  /_/

SURE AI-BOM Generator 0.3.1
AI 규제·표준 요구사항을 반영한 AI-BOM 자동 생성 프로그램
(Compliance-Aware AI-BOM Generation Tool)

Usage:
  sure-aibom scan <target> [options]
  sure-aibom validate <bom> [--spec <1.7|v0.6|3.0.1>]

Commands:
  scan <target>               디렉터리 또는 컨테이너 이미지를 스캔해 AI-BOM 을 만든다
  validate <bom>              BOM 을 --spec 이 고른 스키마로 검증한다 (형식은 문서에서 알아낸다)

Options:
  -o, --output <path>         [scan] 출력 경로 (default: 표준출력)
  --data <path|hf://...>      [scan] 데이터셋. 로컬 경로 또는 hf://datasets/<id>[@<revision>]. 여러 번 줄 수 있음 (optional)
  --format <cyclonedx|spdx>   [scan] 출력 형식 (default: cyclonedx)
  --spec <1.7|v0.6|3.0.1>     [scan] 출력 스펙 (default: cyclonedx 는 1.7, spdx 는 3.0.1)
                                1.7    CycloneDX 1.7 의 properties 로 넣음
                                3.0.1  SPDX 3.0.1 의 CdxPropertiesExtension 으로 넣음
                                v0.6   AI-BOM v0.6 의 필드로 넣음 (cyclonedx, spdx 모두)
                              [validate] 검증할 스키마 (default: CycloneDX 문서는 1.7, SPDX 문서는 3.0.1)
  -v, --verbose               [scan] 항목별 상세 로그
  --version                   버전을 보여 준다
  -h, --help                  도움말을 보여 준다

Examples:
  sure-aibom scan ./project -o bom.cdx.json                               디렉터리를 스캔하여 규제 필드를 CycloneDX 1.7 properties 로 넣음
  sure-aibom scan ./project -o bom.cdx.json --spec v0.6                   디렉터리를 스캔하여 규제 필드를 AI-BOM v0.6 (CycloneDX) 필드로 넣음
  sure-aibom scan ./project -o bom.spdx.json --format spdx                SPDX 3.0.1 로 냄
  sure-aibom scan ./project -o bom.spdx.json --format spdx --spec v0.6    AI-BOM v0.6 (SPDX) 로 냄
  sure-aibom scan ./project -o bom.cdx.json --data ./dataset              로컬 데이터 경로를 함께 지정
  sure-aibom scan ./project -o bom.cdx.json --data hf://datasets/stanfordnlp/imdb
                                                                          HuggingFace 데이터셋을 함께 지정 (@<revision> 으로 고정, 없으면 최신 커밋)

  sure-aibom scan alpine:3.20 -o alpine.cdx.json                          컨테이너 이미지를 스캔
  sure-aibom scan image.tar -o image.cdx.json                             이미지 .tar 를 스캔

  sure-aibom validate bom.cdx.json                                        CycloneDX 1.7 스키마로 검증
  sure-aibom validate bom.cdx.json --spec v0.6                            AI-BOM v0.6 (CycloneDX) 스키마로 검증
  sure-aibom validate bom.spdx.json                                       SPDX 3.0.1 스키마로 검증
  sure-aibom validate bom.spdx.json --spec v0.6                           AI-BOM v0.6 (SPDX) 스키마로 검증

Exit codes:
  0  성공        1  예상하지 못한 오류        2  실행 오류        3  스키마 불일치
```

예상하지 못한 오류는 한 줄로 찍는다 (`[sure-aibom] error: unexpected error: ...`). 환경 변수 `SURE_AIBOM_DEBUG=1` 을 주면 그 아래에 traceback 도 찍는다.

## 출처

- [syft](https://github.com/anchore/syft)
- [cdxgen](https://github.com/CycloneDX/cdxgen)
- [OWASP aibom-generator](https://github.com/GenAI-Security-Project/aibom-generator)

## 라이선스

[Apache License 2.0](LICENSE)
