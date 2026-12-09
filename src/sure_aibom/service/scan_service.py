"""scan 의 단계 순서. 명령줄 인자를 받지 않는다. 단계는 모두 engine 의 파일이고, 여기서는 순서와 단계 줄, 실패 모으기, 다 만든 BOM 쓰기만 맡는다.

controller/scan_controller.py 가 옵션 조합을 확인해 값만 넘기며 scan 을 한 번 부른다. 여기서는 단계마다 stage(단계 이름, 결과)와
utils/log.py 의 log(줄)로 알린다.

    scan    입력 확인(대상 경로, --data 경로, --data 허브 리비전) → S-BOM(syft) → 이미지 받기·풀기 → M-BOM(cdxgen) → AI 서비스
            → M-BOM 보강(로컬 모델, 허브 모델, OWASP) → D-BOM → 병합 → 규제 필드 → SPDX 변환 (--format spdx 일 때만) → BOM 쓰기
            AI 서비스부터 D-BOM 까지는 cdxgen 이 낸 문서를 고치고, 병합이 그것을 syft 문서와 하나로 합친다
            M-BOM 보강은 셋이다. 로컬 모델 파일과 Hub API 는 engine/model.py (enrich_local_models, enrich_hub_models),
            OWASP aibom-generator 는 engine/owasp_aibom_generator.py 다 (enrich_with_owasp_aibom_generator)

입력에 문제가 있거나 syft·cdxgen 이 둘 다 BOM 을 내지 못하면 문서 없이 errors 만 돌려준다.
BOM 은 utils/json_file.py 의 write_json 으로 쓴다 (경로를 받았으면 그 파일에, 아니면 표준출력에).
syft·cdxgen 가운데 하나라도 실패하면 만든 만큼은 돌려주고 failed 에 적는다 (CLI 는 종료 코드 2 로 끝낸다).
"""
from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..domain.components import groups
from ..domain.facts import Facts
from ..domain.formats import SPEC_BY_FORMAT
from ..engine.ai_service import discover_services
from ..engine.cdxgen import run_cdxgen
from ..engine.container_tools import pull_image
from ..engine.dataset import check_data_args, dataset_text, discover_datasets
from ..engine.form import coverage_text, drop_tool_properties, regulate
from ..engine.image_tar import extract_image
from ..engine.merge import merge
from ..engine.model import enrich_hub_models, enrich_local_models, hub_text
from ..engine.owasp_aibom_generator import enrich_with_owasp_aibom_generator, owasp_text
from ..engine.spdx import convert_spdx
from ..engine.syft import run_syft
from ..engine.target import check_target, is_archive, scan_root
from ..utils.counts import plural
from ..utils.exceptions import ImageExtractionError, RunnerError
from ..utils.json_file import write_json
from ..utils.log import log

# 단계 줄은 아래의 stage(단계 한 줄)와 stage_failed(실패한 단계 한 줄과 그 상세)로, 그 밖의 줄(시작, 경고)은 utils/log.py 의 log 로 찍는다.
# engine 모듈은 -v 일 때만 찍히는 detail 을 직접 가져다 쓴다. 단계 줄에 적는 글은 utils/counts.py, domain/components.py 와 그 단계의 engine 파일이 만든다.

STAGE_WIDTH = 42                                   # 단계 이름 뒤 점선까지의 너비. 가장 긴 이름(Enriching M-BOM (OWASP aibom-generator)) 뒤에 점 셋이 남는다


@dataclass
class ScanResult:
    doc: dict | None = None                           # 내보낸 문서. --format spdx 면 SPDX. 만들지 못했으면 None
    bom: dict | None = None                           # 다 만든 CycloneDX 문서. 요약은 이것을 센다
    errors: list[str] = field(default_factory=list)   # 문서를 만들지 못한 이유 (입력 오류, syft·cdxgen 둘 다 실패)
    failed: list[str] = field(default_factory=list)   # 실패한 단계 (syft, cdxgen, pulling image, unpacking image)


def scan(target: str, data: list[str], fmt: str, spec: str, output: str | None) -> ScanResult:
    """입력을 확인하고 단계를 차례로 돌려 BOM 을 만들어 쓴다. output 은 BOM 을 쓸 파일 경로이고, None 이면 표준출력에 쓴다.
    입력에 문제가 있거나 syft·cdxgen 이 둘 다 BOM 을 내지 못하면 errors 만 돌려준다.
    단계마다 stage 로 한 줄씩 찍는다. 항목별 내용은 찍지 않고, 사용자가 할 일이 있는 것(건너뜀·실패)만 그 줄에 붙인다."""
    # 입력 확인: 도구를 돌리기 전에 본다 (경로로 준 대상이 있는가, --data 경로가 있는가, --data 허브 리비전이 있는가).
    # 대상에서 걸리면 --data 는 보지 않는다. 문제가 없으면 시작 줄을 찍는다
    errors = check_target(target) or check_data_args(data)
    if errors:
        return ScanResult(errors=errors)
    log(f"[sure-aibom] Generating {SPEC_BY_FORMAT[fmt][spec].name} for {target}" + (f", data from {', '.join(data)}" if data else ""))

    sbom: dict | None = None                                      # syft 가 낸 문서 (S-BOM). 실패하면 None 으로 남는다
    failed: list[str] = []                                        # 실패한 단계 이름 (syft, pulling image, unpacking image, cdxgen)
    with tempfile.TemporaryDirectory(prefix="sure-aibom-", ignore_cleanup_errors=True) as tmp:   # 이미지를 푼 임시 폴더는 커서 끝나면 지운다
        workdir = Path(tmp)

        # S-BOM (syft): 실패해도 멈추지 않고 failed 에 적어 두고 다음 단계로 간다
        try:
            sbom = run_syft(target, workdir)
            stage("Generating S-BOM (syft)", groups(sbom.get("components") or []))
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
                stage("Generating M-BOM (cdxgen)", groups(ai_bom.get("components") or [], skip=("datasets",)))
            except RunnerError as e:
                stage_failed("Generating M-BOM (cdxgen)", e)
                failed.append("cdxgen")

        # 둘 다 실패: syft 와 cdxgen 이 모두 문서를 내지 못했으면 뒤 단계를 하지 않고 끝낸다. 하나라도 있으면 계속한다
        if sbom is None and ai_bom is None:
            return ScanResult(errors=["neither syft nor cdxgen produced a BOM"], failed=failed)
        if ai_bom is None:
            ai_bom = {"components": []}                           # cdxgen 이 없어도 --data 와 코드에서 찾는 데이터셋, SDK 로 부르는 서비스는 만든다

        facts = Facts()                                           # CycloneDX 에 자리가 없어 메모리로만 들고 가는 값 (SPDX 출력만 쓴다)
        scan_dir = scan_dir or target                             # 뒤 단계가 볼 경로. 디렉터리나 이미지를 푼 폴더. 못 풀었으면 .tar 파일이나 이미지 이름이라 읽을 파일이 없다

        # AI 서비스: cdxgen 이 낸 서비스 가운데 코드가 SDK 로 부르는 것만 남긴다 (import 는 직접 읽는다)
        ai_bom = discover_services(ai_bom, scan_dir)

        # M-BOM 보강: 로컬 모델 파일, Hub API, OWASP aibom-generator 순서로 채운다
        ai_bom = enrich_local_models(ai_bom, scan_dir)

        hub_report: dict = {}
        ai_bom = enrich_hub_models(ai_bom, report=hub_report, facts=facts)
        stage("Enriching M-BOM (Hub API)", hub_text(hub_report))

        owasp_report: dict = {}
        ai_bom = enrich_with_owasp_aibom_generator(ai_bom, workdir, report=owasp_report)
        stage("Enriching M-BOM (OWASP aibom-generator)", owasp_text(owasp_report))
        for hf_id, reason in owasp_report["errors"].items():      # 보강은 선택 단계라 실패해도 failed 에 넣지 않고 이유만 알린다
            log(f"[sure-aibom]   {hf_id}: {reason}")

        # D-BOM: 허브 모델 카드의 데이터셋은 M-BOM 보강이 받아 둔 Hub API 응답에서 읽는다 (같은 응답을 다시 받지 않는다)
        dataset_report: dict = {}
        ai_bom = discover_datasets(ai_bom, scan_dir, report=dataset_report, data_paths=data,
                                   model_infos=hub_report["model_infos"], hub_reachable=hub_report["hub_reachable"], facts=facts)
        stage("Generating D-BOM", dataset_text(dataset_report))
        for path in dataset_report["empty_data_paths"]:
            log(f"[sure-aibom] warning: no data files in {path}")
        for ref in dataset_report["unresolved_hub_data"]:
            log(f"[sure-aibom] warning: huggingface.co lookup failed for {ref}, kept as given")

        # 병합: 다 채운 뒤에 syft 문서와 하나로 합친다. 병합이 bom-ref 를 다시 매기면서 facts 의 기록도 새 bom-ref 로 옮긴다
        merged = merge([doc for doc in (sbom, ai_bom) if doc is not None], root=scan_root(target, image_name), facts=facts)
        stage("Merging BOMs", plural(len(merged["components"]), "component"))      # 합친 뒤의 수. 끝의 Wrote 줄이 세는 수와 같다

        # 규제 필드: 앞 단계들이 모아 둔 값을 aibom-v0.6 필드로 옮긴다. 형태는 spec 이 정한다 (1.7 은 properties 형, v0.6 과 3.0.1 은 typed 형)
        regulation_report: dict = {}
        merged = regulate(merged, form=SPEC_BY_FORMAT[fmt][spec].form, report=regulation_report)
        stage("Placing regulation fields", coverage_text(regulation_report))
        merged = drop_tool_properties(merged)                     # 출력의 properties 는 aibom:* 뿐이다

        # SPDX 변환: --format spdx 일 때만 한다. 값은 CycloneDX 로 다 만들고 마지막에 모양만 바꾼다
        out_doc = merged
        if fmt == "spdx":
            out_doc = convert_spdx(merged, spec, facts=facts)
            graph = out_doc["@graph"]
            stage(f"Converting to {SPEC_BY_FORMAT[fmt][spec].name}",
                  f"{plural(sum(1 for e in graph if e['type'] not in ('CreationInfo', 'Relationship')), 'element')}, "
                  f"{plural(sum(1 for e in graph if e['type'] == 'Relationship'), 'relationship')}")

        # BOM 쓰기: 받은 경로의 파일에, 경로를 받지 않았으면 표준출력에 쓴다
        write_json(out_doc, output)
        return ScanResult(doc=out_doc, bom=merged, failed=failed)


def stage(label: str, result: str = "") -> None:
    dots = "." * max(3, STAGE_WIDTH - len(label))
    log(f"[sure-aibom] {label} {dots} {result}".rstrip())


def stage_failed(label: str, error: Exception) -> None:
    """오류의 첫 줄을 단계 줄에 적고, 나머지 줄은 끝의 열 줄만 들여서 찍는다 (도구의 표준에러는 길다)."""
    first, *rest = str(error).splitlines() or [""]
    stage(label, f"failed: {first}")
    for line in [r for r in rest if r.strip()][-10:]:
        log(f"[sure-aibom]   {line}")
