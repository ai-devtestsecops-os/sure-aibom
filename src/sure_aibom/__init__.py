"""sure-aibom. syft, cdxgen, OWASP aibom-generator 를 묶어 AI-BOM 을 만든다.

    cli.py → controller/ → service/ → engine/      호출은 위에서 아래로만 한다
    domain/                                       층 사이에서 주고받는 값을 정하는 상수와 클래스
    utils/                                        sure-aibom 에 의존하지 않는 범용 기능

domain 과 utils 는 모든 층에서 사용할 수 있다.
코드의 위치는 다음 순서로 정한다. sure-aibom 에 의존하지 않으면 utils, 층 사이에서 주고받는 값을 정하는 상수와 클래스면 domain,
engine 의 작업들만 공유하면 engine/common, 그 밖에는 하는 일이 정의에 맞는 층에 둔다.
"""
from importlib.metadata import version

NAME = "SURE AI-BOM Generator"       # 프로그램의 이름
__version__ = version("sure-aibom")   # 설치된 sure-aibom 의 버전 (pyproject.toml 의 version)
