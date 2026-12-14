"""scan 의 단계 순서. 명령줄 인자를 받지 않는다. 단계는 모두 engine 의 파일이고, 여기서는 spec 고르기, 경로의 ~ 펼치기, 순서와 진행 중에 찍는 줄(시작 줄, 단계 줄, 경고 줄),
다 만든 BOM 쓰기, 어떻게 끝났는지를 담은 결과(domain/result.py 의 Result) 돌려주기만 맡는다.

controller/scan_controller.py 가 받은 옵션을 넘기며 scan 을 한 번 부르고, scan 이 돌려준 Result 를 줄로 찍고 종료 코드로 바꾼다.
여기서는 단계마다 stage(단계 이름, 결과)와 utils/log.py 의 log(줄)로 알린다.

    scan    spec 고르기(주지 않았으면 그 형식의 기본, 그 형식의 것이 아니면 끝) → 경로 펼치기(대상, --data, BOM 을 쓸 경로의 ~)
            → 입력 확인(대상 경로, --data 경로, --data 허브 리비전)
            → S-BOM(syft) → 이미지 받기·풀기 → M-BOM(cdxgen) → AI 서비스
            → M-BOM 보강(로컬 모델, 허브 모델, OWASP) → D-BOM → 병합 → 규제 필드 → SPDX 변환 (--format spdx 일 때만) → BOM 쓰기 → 요약
            AI 서비스부터 D-BOM 까지는 cdxgen 이 낸 문서를 고치고, 병합이 그것을 syft 문서와 하나로 합친다
            M-BOM 보강은 셋이다. 로컬 모델 파일과 Hub API 는 engine/model.py (enrich_local_models, enrich_hub_models),
            OWASP aibom-generator 는 engine/owasp_aibom_generator.py 다 (enrich_with_owasp_aibom_generator)

준 spec 이 그 형식의 것이 아니거나, 입력에 문제가 있거나, syft·cdxgen 이 둘 다 BOM 을 내지 못하면 그 이유를 errors 에 담아 ERROR 로 돌려준다.
BOM 은 utils/json_file.py 의 write_json 으로 쓴다 (경로를 받았으면 그 파일에, 아니면 표준출력에). 파일에 쓰지 못해도 그 이유를 담아 ERROR 로 돌려준다.
syft·cdxgen 가운데 하나라도 실패하면 만든 만큼은 쓰고, 요약 글과 모자란 BOM 이라는 이유를 같이 담아 ERROR 로 돌려준다.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from ..domain.components import groups
from ..domain.facts import Facts
from ..domain.formats import SPEC_BY_FORMAT, default_spec
from ..domain.result import ERROR, OK, Result
from ..engine.ai_service import discover_services
from ..engine.cdxgen import empty_bom, run_cdxgen
from ..engine.container_tools import pull_image
from ..engine.dataset import DatasetReport, check_data_args, discover_datasets
from ..engine.form import RegulationReport, drop_tool_properties, regulate
from ..engine.image_tar import extract_image
from ..engine.merge import merge, merge_text, summary_text
from ..engine.model import HubReport, enrich_hub_models, enrich_local_models
from ..engine.owasp_aibom_generator import OwaspReport, enrich_with_owasp_aibom_generator
from ..engine.spdx import convert_spdx, spdx_text
from ..engine.syft import run_syft
from ..engine.target import check_target, is_archive, scan_root
from ..utils.counts import plural
from ..utils.exceptions import ImageExtractionError, RunnerError
from ..utils.json_file import write_json
from ..utils.log import log

# 단계 줄은 아래의 stage(단계 한 줄)와 stage_failed(실패한 단계 한 줄과 그 상세)로, 시작 줄과 경고 줄은 utils/log.py 의 log 로 찍는다.
# engine 모듈은 -v 일 때만 찍히는 detail 을 직접 가져다 쓴다. 단계 줄과 요약에 적는 글은 utils/counts.py, domain/components.py 와 그 단계의 engine 파일이 만든다.

STAGE_WIDTH = 42                                   # 단계 이름 뒤 점선까지의 너비. 가장 긴 이름(Enriching M-BOM (OWASP aibom-generator)) 뒤에 점 셋이 남는다


def scan(target: str, data: list[str], fmt: str, spec: str | None, output: str | None) -> Result:
    """입력을 확인하고 단계를 차례로 돌려 BOM 을 만들어 쓰고, 어떻게 끝났는지를 Result 로 돌려준다. output 은 BOM 을 쓸 파일 경로이고, None 이면 표준출력에 쓴다.
    spec 을 주지 않으면 CycloneDX 는 1.7, SPDX 는 3.0.1 로 만든다. target, data, output 의 경로는 맨 앞의 ~ 를 홈 폴더로 펼쳐서 쓴다.
    준 spec 이 그 형식의 것이 아니거나, 입력에 문제가 있거나, syft·cdxgen 이 둘 다 BOM 을 내지 못하거나, BOM 을 파일에 쓰지 못하면 그 이유를 errors 에 담아 ERROR 로 돌려준다.
    syft·cdxgen 가운데 하나라도 실패하면 BOM 을 쓰고도 ERROR 다 (CI 가 모자란 BOM 을 성공으로 넘기지 않게). 그 밖에는 OK 다.
    BOM 을 썼으면 요약 글(Wrote ...)을 message 에 담는다. 단계마다 stage 로 한 줄씩 찍는다. 항목별 내용은 찍지 않고, 사용자가 할 일이 있는 것(건너뜀·실패)만 단계 줄에 붙인다."""
    # spec 고르기: 주지 않았으면 그 형식의 기본 spec 을 쓴다. 준 spec 이 그 형식의 것이 아니면 그 이유를 돌려주고 끝낸다
    spec = spec or default_spec(fmt)
    if spec not in SPEC_BY_FORMAT[fmt]:
        return Result(ERROR, errors=[f"--spec {spec} is not a {fmt} spec (use {' or '.join(SPEC_BY_FORMAT[fmt])})"])

    # 경로 펼치기: target, data, output 의 값 맨 앞의 ~ 를 홈 폴더로 펼친다. 셸이 펼치지 않은 채로도 온다 (따옴표 안, --output=~/x, 명령줄이 아닌 곳에서 부를 때).
    # ~ 로 시작하지 않는 값(이미지 이름, hf://...)과 모르는 사용자의 ~이름 은 그대로다
    target = os.path.expanduser(target)
    data = [os.path.expanduser(d) for d in data]
    output = os.path.expanduser(output) if output else output

    # 입력 확인: 도구를 돌리기 전에 본다 (경로로 준 대상이 있는가, --data 경로가 있는가, --data 허브 리비전이 있는가).
    # 대상에서 걸리면 --data 는 보지 않는다. 문제가 있으면 그 이유를 돌려주고 끝내고, 없으면 시작 줄을 찍는다
    errors = check_target(target) or check_data_args(data)
    if errors:
        return Result(ERROR, errors=errors)
    log(f"[sure-aibom] Generating {SPEC_BY_FORMAT[fmt][spec].name} for {target}" + (f", data from {', '.join(data)}" if data else ""))

    sbom: dict | None = None                                      # syft 가 낸 문서 (S-BOM). 실패하면 None 으로 남는다
    failed: list[str] = []                                        # 실패한 단계 이름 (syft, pulling image, unpacking image, cdxgen)
    with tempfile.TemporaryDirectory(prefix="sure-aibom-", ignore_cleanup_errors=True) as tmp:   # 이미지를 푼 임시 폴더는 커서 끝나면 지운다
        workdir = Path(tmp)

        # S-BOM (syft): 실패해도 멈추지 않고 failed 에 적어 두고 다음 단계로 간다
        try:
            sbom = run_syft(target, workdir)
            stage("Generating S-BOM (syft)", groups(sbom))
        except RunnerError as e:
            stage_failed("Generating S-BOM (syft)", e)
            failed.append("syft")

        # 이미지 받기·풀기: 대상이 디렉터리가 아닐 때만 한다. 이미지는 syft 만 그대로 읽고, M-BOM·D-BOM 단계는 이미지를 푼 디렉터리에 대해 돌린다 (engine/image_tar.py 참고)
        scan_dir: str | None = target                             # cdxgen·AI 서비스·D-BOM 이 볼 디렉터리. 디렉터리면 그 경로, 이미지면 푼 폴더, 못 풀면 None
        image_name: str | None = None                             # tar 에 적힌 이미지 이름 (예: aiapp:demo). 루트 컴포넌트 이름이 된다
        if not Path(target).is_dir():                             # 이미지일 때 (.tar 파일이나 이미지 이름)
            scan_dir = None                                       # 아직 풀기 전이라 볼 디렉터리가 없다. 풀면 푼 폴더가 된다
            tar: Path | None = Path(target)                       # 풀 이미지 tar 파일. .tar 로 줬으면 그 파일, 이름으로 줬으면 받은 파일, 받지 못하면 None
            if not is_archive(target):
                # 이미지 이름으로 줬으면 docker·podman·crane 중 있는 도구로 받아 tar 로 만든다
                try:
                    tar, tool = pull_image(target, workdir)
                    stage(f"Pulling image ({tool})", "done")
                except RunnerError as e:
                    stage_failed("Pulling image", e)
                    failed.append("pulling image")
                    tar = None
            if tar is not None:
                try:
                    layers, image_name = extract_image(tar, workdir / "rootfs")   # 레이어를 rootfs 에 차례로 푼다
                    stage("Unpacking image", plural(layers, "layer"))
                    scan_dir = str(workdir / "rootfs")            # 이후 단계는 푼 폴더를 본다
                except ImageExtractionError as e:
                    stage_failed("Unpacking image", e)
                    failed.append("unpacking image")

        # M-BOM (cdxgen): 볼 디렉터리가 없으면(이미지를 풀지 못했으면) 건너뛴다
        ai_bom: dict | None = None                                # cdxgen 이 낸 문서 (M-BOM). 병합 앞의 단계들이 이 문서를 고친다
        if scan_dir is None:
            stage("Generating M-BOM (cdxgen)", "skipped: image not unpacked")
        else:
            try:
                ai_bom = run_cdxgen(scan_dir, workdir)
                # cdxgen 이 만든 데이터셋은 이름뿐인 참조라 여기서 세지 않는다 (D-BOM 이 채워서 거기서 센다)
                stage("Generating M-BOM (cdxgen)", groups(ai_bom, skip=("datasets",)))
            except RunnerError as e:
                stage_failed("Generating M-BOM (cdxgen)", e)
                failed.append("cdxgen")

        # 둘 다 실패: syft 와 cdxgen 이 모두 문서를 내지 못했으면 뒤 단계를 하지 않고 끝낸다. 하나라도 있으면 계속한다
        if sbom is None and ai_bom is None:
            return Result(ERROR, errors=["neither syft nor cdxgen produced a BOM"])
        if ai_bom is None:
            ai_bom = empty_bom()                                  # cdxgen 이 없어도 --data 와 코드에서 찾는 데이터셋, SDK 로 부르는 서비스는 만든다

        facts = Facts()                                           # CycloneDX 에 자리가 없어 메모리로만 들고 가는 값 (SPDX 출력만 쓴다)
        scan_dir = scan_dir or target                             # 뒤 단계가 볼 경로. 디렉터리나 이미지를 푼 폴더. 못 풀었으면 .tar 파일이나 이미지 이름이라 읽을 파일이 없다

        # AI 서비스: cdxgen 이 낸 서비스 가운데 코드가 SDK 로 부르는 것만 남긴다 (import 는 직접 읽는다)
        ai_bom = discover_services(ai_bom, scan_dir)

        # M-BOM 보강: 로컬 모델 파일, Hub API, OWASP aibom-generator 순서로 채운다
        ai_bom = enrich_local_models(ai_bom, scan_dir)

        hub_report = HubReport()
        ai_bom = enrich_hub_models(ai_bom, report=hub_report, facts=facts)
        stage("Enriching M-BOM (Hub API)", hub_report.text())

        owasp_report = OwaspReport()
        ai_bom = enrich_with_owasp_aibom_generator(ai_bom, workdir, report=owasp_report)
        stage("Enriching M-BOM (OWASP aibom-generator)", owasp_report.text())
        for line in owasp_report.warnings():                      # 보강은 선택 단계라 실패해도 failed 에 넣지 않고 이유만 알린다
            log(f"[sure-aibom]   {line}")

        # D-BOM: 허브 모델 카드의 데이터셋은 M-BOM 보강이 받아 둔 Hub API 응답에서 읽는다 (같은 응답을 다시 받지 않는다)
        dataset_report = DatasetReport()
        ai_bom = discover_datasets(ai_bom, scan_dir, report=dataset_report, data_paths=data,
                                   model_infos=hub_report.model_infos, hub_reachable=hub_report.hub_reachable, facts=facts)
        stage("Generating D-BOM", dataset_report.text())
        for line in dataset_report.warnings():
            log(f"[sure-aibom] warning: {line}")

        # 병합: 다 채운 뒤에 syft 문서와 하나로 합친다. 병합이 bom-ref 를 다시 매기면서 facts 의 기록도 새 bom-ref 로 옮긴다
        merged = merge([doc for doc in (sbom, ai_bom) if doc is not None], root=scan_root(target, image_name), facts=facts)
        stage("Merging BOMs", merge_text(merged))                                  # 합친 뒤의 수. 끝의 Wrote 줄이 세는 수와 같다

        # 규제 필드: 앞 단계들이 모아 둔 값을 aibom-v0.6 필드로 옮긴다. 형태는 spec 이 정한다 (1.7 은 properties 형, v0.6 과 3.0.1 은 typed 형)
        regulation_report = RegulationReport()
        merged = regulate(merged, form=SPEC_BY_FORMAT[fmt][spec].form, report=regulation_report)
        stage("Placing regulation fields", regulation_report.text())
        merged = drop_tool_properties(merged)                     # 출력의 properties 는 aibom:* 뿐이다

        # SPDX 변환: --format spdx 일 때만 한다. 값은 CycloneDX 로 다 만들고 마지막에 모양만 바꾼다
        out_doc = merged
        if fmt == "spdx":
            out_doc = convert_spdx(merged, spec, facts=facts)
            stage(f"Converting to {SPEC_BY_FORMAT[fmt][spec].name}", spdx_text(out_doc))

        # BOM 쓰기: 받은 경로의 파일에, 경로를 받지 않았으면 표준출력에 쓴다. 파일에 쓰지 못하면 그 이유를 돌려주고 끝낸다
        error = write_json(out_doc, output)
        if error is not None:
            return Result(ERROR, errors=[error])

    # 결과: 요약 글 한 줄을 담는다. 단계 줄들을 더하지 않고 다 만든 BOM 을 다시 센다 (병합·별칭 합치기로 줄어든 만큼이 여기 반영된다).
    # 실패한 단계가 있으면 모자란 BOM 이라는 이유를 같이 담아 ERROR 로 돌려준다
    summary = f"Wrote {output or 'stdout'} ({summary_text(merged)})"
    if failed:
        return Result(ERROR, summary, [f"{' and '.join(failed)} failed, so the BOM is incomplete"])
    return Result(OK, summary)


def stage(label: str, result: str = "") -> None:
    dots = "." * max(3, STAGE_WIDTH - len(label))
    log(f"[sure-aibom] {label} {dots} {result}".rstrip())


def stage_failed(label: str, error: Exception) -> None:
    """오류의 첫 줄을 단계 줄에 적고, 나머지 줄은 끝의 열 줄만 들여서 찍는다 (도구의 표준에러는 길다)."""
    first, *rest = str(error).splitlines() or [""]
    stage(label, f"failed: {first}")
    for line in [r for r in rest if r.strip()][-10:]:
        log(f"[sure-aibom]   {line}")
