"""sure-aibom — syft, cdxgen, OWASP aibom-generator 를 묶어 AI-BOM 을 만든다.

    cli.py → controller/ → service/ → engine/      위에서 아래로만 부른다
    domain/                                       sure-aibom 이 정한 값과 자료형 가운데 두 층 이상이 가져다 쓰는 것
    utils/                                        sure-aibom 을 모르는 것
"""
from importlib.metadata import version

NAME = "SURE AI-BOM Generator"
__version__ = version("sure-aibom")   # 설치된 sure-aibom 의 버전. pyproject.toml 의 version 이다
