"""sure-aibom. syft, cdxgen, OWASP aibom-generator 를 묶어 AI-BOM 을 만든다.

    cli.py → controller/ → service/ → engine/      위에서 아래로만 부른다
    domain/                                       sure-aibom 이 정한 것 가운데 두 층 이상이 같이 쓰는 것
    utils/                                        sure-aibom 에 의존하지 않는 것
"""
from importlib.metadata import version

NAME = "SURE AI-BOM Generator"       # 프로그램의 이름
__version__ = version("sure-aibom")   # 설치된 sure-aibom 의 버전 (pyproject.toml 의 version)
