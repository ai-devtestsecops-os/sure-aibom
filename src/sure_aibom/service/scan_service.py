"""scan 의 처리 흐름을 제어하고, 결과를 돌려준다 (domain/result.py 의 Result).

    scan    spec 고르기 → 입력 확인(대상, --data) → 시작 줄
            → S-BOM(syft) → 이미지 받기 → 이미지 풀기 → M-BOM(cdxgen) → AI 서비스 수정
            → M-BOM 보강(로컬 모델 파일, Hub API, OWASP aibom-generator) → D-BOM → 병합 → 규제 필드 → SPDX 변환 (형식이 spdx 일 때만) → BOM 쓰기

처리를 중단해야 하는 오류는 StopError 다 (utils/exceptions.py). 발견한 곳에서 던지고, scan 에서만 받는다.
형식에 없는 spec, 없는 대상, 틀린 --data, syft·cdxgen 둘 다 실패, BOM 을 쓰지 못함이 그 경우다.

돌려주는 Result:
    OK           BOM 을 빠짐없이 썼다. message 는 요약 글이다 (Wrote ...)
    ERROR        StopError 로 멈췄다. errors 는 그 이유다
                 BOM 은 썼지만 실패한 단계가 있다 (syft, 이미지 받기, 이미지 풀기, cdxgen). message 는 요약 글이고, errors 는 실패한 단계다
    UNEXPECTED   예상하지 못한 예외가 났다. errors 는 그 종류와 글이고, trace 는 traceback 이다
"""
from __future__ import annotations

import tempfile
import traceback
from pathlib import Path

from ..domain.facts import Facts
from ..domain.formats import SPEC_BY_FORMAT
from ..domain.result import ERROR, OK, UNEXPECTED, Result
from ..engine.ai_service import discover_services
from ..engine.cdxgen import empty_bom, generate_mbom
from ..engine.container_tools import pull_image
from ..engine.dataset import check_data_args, generate_dbom
from ..engine.form import drop_tool_properties, place_regulation_fields
from ..engine.image_tar import unpack_image
from ..engine.merge import merge_boms, summary_text
from ..engine.model import enrich_hub_models, enrich_local_models
from ..engine.owasp_aibom_generator import enrich_with_owasp_aibom_generator
from ..engine.spdx import convert_to_spdx
from ..engine.spec import resolve_spec
from ..engine.syft import generate_sbom
from ..engine.target import check_target, scan_root
from ..utils.exceptions import StopError
from ..utils.json_file import write_json
from ..utils.log import log


def scan(target: str, data: list[str], fmt: str, spec: str | None, output: str | None) -> Result:
    """스캔 대상의 BOM 을 만들어 쓰고 Result 를 돌려준다.
        target   스캔 대상 (디렉터리, 이미지 tar, 이미지 이름)
        data     데이터셋으로 넣을 것들 (로컬 경로, hf://datasets/<id>[@<리비전>])
        fmt      출력 형식 (cyclonedx, spdx)
        spec     출력 spec (cyclonedx: 1.7, v0.6. spdx: 3.0.1, v0.6). None 이면 그 형식의 첫째
        output   BOM 을 쓸 파일 경로. None 이면 표준출력"""
    try:
        # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 StopError 다
        spec = resolve_spec(fmt, spec)

        # 입력 확인: 대상 경로가 있는지, --data 값의 꼴이 맞고 그 경로나 허브 리비전이 있는지 확인한다. 문제가 있으면 StopError 다
        check_target(target)
        check_data_args(data)

        # 시작 줄
        log(f"[sure-aibom] Generating {SPEC_BY_FORMAT[fmt][spec].name} for {target}" + (f", data from {', '.join(data)}" if data else ""))

        failed: list[str] = []                                        # 실패한 단계 이름 (syft, pulling image, unpacking image, cdxgen)
        with tempfile.TemporaryDirectory(prefix="sure-aibom-", ignore_cleanup_errors=True) as tmp:   # 임시 작업 폴더. 끝나면 지운다
            workdir = Path(tmp)

            # S-BOM (syft): syft 로 S-BOM 을 생성한다
            sbom = generate_sbom(target, workdir, failed)

            # 이미지 받기: 대상이 이미지 이름이면 tar 로 받는다
            source = pull_image(target, workdir, failed)

            # 이미지 풀기: 이미지 tar 를 디렉터리로 푼다
            scan_dir, image_name = unpack_image(source, workdir, failed)  # scan_dir: 파일을 읽을 디렉터리
                                                                          # image_name: tar 에 적힌 이미지 이름

            # M-BOM (cdxgen): cdxgen 으로 M-BOM 을 생성한다
            ai_bom = generate_mbom(scan_dir, workdir, failed)

            # 둘 다 실패: syft 와 cdxgen 이 모두 문서를 내지 못했으면 StopError 다
            if sbom is None and ai_bom is None:
                raise StopError("neither syft nor cdxgen produced a BOM")
            ai_bom = ai_bom or empty_bom()                            # cdxgen 문서가 없으면 빈 문서를 쓴다

            facts = Facts()                                           # CycloneDX 문서에 자리가 없어 메모리로만 들고 가는 값

            # AI 서비스 수정: AI 서비스를 코드의 SDK import 에 맞춰 고친다
            ai_bom = discover_services(ai_bom, scan_dir)

            # M-BOM 보강: 로컬 모델 파일, Hub API, OWASP aibom-generator 순서로 모델의 빈 필드를 채운다
            ai_bom = enrich_local_models(ai_bom, scan_dir)
            ai_bom, model_infos, hub_reachable = enrich_hub_models(ai_bom, facts=facts)
            ai_bom = enrich_with_owasp_aibom_generator(ai_bom, workdir)

            # D-BOM: D-BOM 을 생성한다
            ai_bom = generate_dbom(ai_bom, scan_dir, data, model_infos, hub_reachable, facts)

            # 병합: S-BOM 과 M-BOM, D-BOM 을 한 문서로 합친다
            merged = merge_boms([sbom, ai_bom], root=scan_root(target, image_name), facts=facts)

            # 규제 필드: 모아 둔 값을 규제 필드로 옮긴다. 형태는 spec 이 정한다 (properties, typed)
            merged = place_regulation_fields(merged, SPEC_BY_FORMAT[fmt][spec].form)
            merged = drop_tool_properties(merged)                     # 도구가 낸 프로퍼티를 버린다

            # SPDX 변환: 형식이 spdx 일 때만 한다
            out_doc = convert_to_spdx(merged, spec, facts) if fmt == "spdx" else merged

            # BOM 쓰기: 파일에 쓰지 못하면 StopError 다
            write_json(out_doc, output)

        # 결과: message 는 요약 글이다. 실패한 단계가 있으면 불완전한 BOM 이라는 이유를 errors 에 담아 ERROR 로 돌려준다
        summary = f"Wrote {output or 'stdout'} ({summary_text(merged)})"
        if failed:
            return Result(ERROR, summary, [f"{' and '.join(failed)} failed, so the BOM is incomplete"])
        return Result(OK, summary)
    except StopError as e:
        # StopError: 그 이유를 errors 에 담아 ERROR 로 돌려준다
        return Result(ERROR, errors=e.reasons)
    except Exception as e:
        # 예상하지 못한 오류: 오류의 종류와 글을 errors 에, traceback 을 trace 에 담아 UNEXPECTED 로 돌려준다
        return Result(UNEXPECTED, errors=[f"unexpected error: {type(e).__name__}: {e}"], trace=traceback.format_exc())
