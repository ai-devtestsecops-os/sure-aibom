"""OWASP aibom-generator 로 허브 모델을 보강한다.

    enrich_with_owasp_aibom_generator   허브 모델 보강 (aibom-generator 출력의 규제 필드 원본)

aibom-generator 는 이렇게 돌린다. 디렉터리를 받지 못하고 Hugging Face 모델 id 만 받아서 허브 모델마다 한 번씩 돌린다.
    AIBOM_GENERATOR_DIR=/path/to/aibom-generator
    python -m src.cli <owner/model> -o <out>
        python -m src.cli   콘솔 스크립트 이름 aibom 이 cdxgen 의 aibom 과 겹쳐서 모듈 경로로 부른다
        <owner/model>       허브 모델 (purl 이 pkg:huggingface/<ns>/<name> 이고 로컬 모델 파일에서 찾은 것이 아닌 모델. common/component.py 의 hub_model_id)

출력에서 쓰는 것:
    가져오는 것   규제 필드 원본 (OWASP_SOURCES: modelCard.properties 의 하이퍼파라미터 묶음과 개별 키, contextLength,
                  runtimeRequirement, safetensors_total_parameters). 가져온 원본이 없으면 실패로 센다
    버리는 것     나머지 전부. 값이 없을 때 고정값(description "No description available", task text-generation, modelArchitecture
                  transformer)을 채우고, README 를 정규식으로 잘라 technicalLimitations·datasets 를 만들며, 허브에 없는 저장소에도
                  실패하지 않고 그런 BOM 을 낸다
    도구 항목     원본을 가져온 출력이 metadata.tools 에 자기를 적은 항목. 문서의 도구 목록에 더한다 ((이름, 버전)이 같은 것은 한 번만)
"""
from __future__ import annotations

import copy
import os
import sys
from pathlib import Path

from ..utils.counts import plural
from ..utils.exceptions import RunnerError
from ..utils.log import detail
from ..utils.proc import load_json_file, run
from .common import hub
from .common.component import HYPERPARAMETER_BY_PROPERTY, HYPERPARAMETER_JSON, hub_model_id
from .common.stage import note, stage

# aibom-generator 출력에서 가져오는 규제 필드 원본의 프로퍼티 이름 (form 이 읽는 키 가운데 aibom-generator 가 내는 것)
OWASP_SOURCES = frozenset({HYPERPARAMETER_JSON, *HYPERPARAMETER_BY_PROPERTY, "genai:aibom:modelcard:contextLength",
                           "owasp:aibom:distribution:runtimeRequirement", "safetensors_total_parameters"})


OWASP_STAGE = "Enriching M-BOM (OWASP aibom-generator)"    # 단계 줄에 적는 단계 이름


def enrich_with_owasp_aibom_generator(doc: dict, workdir: Path) -> dict:
    """허브 모델마다 aibom-generator 를 돌려 그 출력의 규제 필드 원본을 모델 컴포넌트의 modelCard.properties 에 더하고, 단계 줄을 찍은 뒤 문서를 돌려준다.
        단계 줄              "3 hub models" · "2 of 3 hub models (1 failed)" · "skipped: AIBOM_GENERATOR_DIR not set"
        돌릴 수 없을 때      문서를 그대로 돌려준다 (클론이 없거나 허브에 닿지 않을 때)
        실패한 모델          나머지 모델은 돌리고, 단계 줄 아래에 이유를 한 줄씩 들여서 찍는다 ("acme/bert: aibom-generator exited with 1 for acme/bert").
                             꼭 있어야 하는 값이 아니라서 불완전한 BOM 으로 치지 않는다"""
    targets = {hf: c for c in doc.get("components", []) if (hf := hub_model_id(c))}
    if not targets:
        stage(OWASP_STAGE, "skipped: no Hugging Face models")
        return doc
    reason = _skip_reason()
    if reason:
        detail(f"[enrich] aibom-generator skipped for {len(targets)} hub model{'s' if len(targets) != 1 else ''}: {reason}")
        stage(OWASP_STAGE, f"skipped: {reason}")
        return doc
    enriched = 0                                             # 원본을 가져온 수
    errors: dict[str, str] = {}                              # 실패한 id → 이유의 첫 줄
    used_tools: list[dict] = []                              # 원본을 가져온 출력의 도구 항목
    for hf_id, comp in targets.items():
        try:
            owasp = _run_owasp_aibom_generator(hf_id, workdir)
        except RunnerError as e:
            detail(f"[enrich] {hf_id}: {e}")
            errors[hf_id] = (str(e).splitlines() or ["failed"])[0]
            continue
        src = next((c for c in owasp.get("components", []) if c.get("type") == "machine-learning-model"), None)
        taken = _apply_owasp(comp, src) if src else 0
        if taken:
            enriched += 1
            used_tools += _tools_of(owasp)
        else:
            errors[hf_id] = ("no regulation values in the aibom-generator output" if src
                             else "no model component in the aibom-generator output")
    _add_tools(doc, used_tools)
    if errors:
        stage(OWASP_STAGE, f"{enriched} of {plural(len(targets), 'hub model')} ({len(errors)} failed)")
    else:
        stage(OWASP_STAGE, plural(enriched, "hub model"))
    for hf_id, reason in errors.items():
        note(f"  {hf_id}: {reason}")
    return doc


def _skip_reason() -> str | None:
    """aibom-generator 를 돌릴 수 없는 이유를 돌려준다 (단계 줄에 그대로 찍는 영어 글). 돌릴 수 있으면 None 이다.
    클론을 먼저 보고 허브에 닿는지는 마지막에 본다."""
    repo = os.environ.get("AIBOM_GENERATOR_DIR")
    if not repo:
        return "AIBOM_GENERATOR_DIR not set"
    if not Path(repo).is_dir():
        return f"AIBOM_GENERATOR_DIR not found: {repo}"
    if not (Path(repo) / "src" / "cli.py").is_file():
        return f"AIBOM_GENERATOR_DIR is not an aibom-generator clone (no src/cli.py): {repo}"
    if not hub.hf_reachable():
        return "huggingface.co unreachable"
    return None


def _run_owasp_aibom_generator(hf_id: str, workdir: Path) -> dict:
    """허브 모델 하나에 aibom-generator 를 돌려 그 출력 BOM 을 돌려준다. 도구가 실패하거나 출력이 없으면 RunnerError 다."""
    repo = os.environ.get("AIBOM_GENERATOR_DIR")
    if not repo:
        raise RunnerError("AIBOM_GENERATOR_DIR not set")
    python = sys.executable
    safe = hf_id.replace("/", "__")
    out = workdir / f"owasp.{safe}.cdx.json"
    cmd = [python, "-m", "src.cli", hf_id, "-o", str(out)]
    proc = run(cmd, cwd=repo)
    if proc.returncode != 0:
        raise RunnerError(f"aibom-generator exited with {proc.returncode} for {hf_id}\n{proc.stderr[-2000:]}")
    return load_json_file(out, "aibom-generator")


def _apply_owasp(dst: dict, src: dict) -> int:
    """src(aibom-generator 출력의 모델)의 modelCard.properties 가운데 규제 필드 원본만 dst 에 더하고, 그 수(이미 있던 것 포함)를 돌려준다."""
    keep = [p for p in ((src.get("modelCard") or {}).get("properties") or [])
            if isinstance(p, dict) and p.get("name") in OWASP_SOURCES and isinstance(p.get("value"), str)]
    if keep:
        card = dst.setdefault("modelCard", {})
        seen = {(p.get("name"), p.get("value")) for p in card.get("properties") or []}
        card["properties"] = (card.get("properties") or []) + [p for p in keep if (p["name"], p["value"]) not in seen]
    return len(keep)


def _tools_of(owasp: dict) -> list[dict]:
    """aibom-generator 출력의 metadata.tools 에 적힌 도구 항목을 돌려준다 (1.5 이후의 components 꼴, 그 전의 배열 꼴 모두)."""
    tools = (owasp.get("metadata") or {}).get("tools")
    items = tools.get("components") if isinstance(tools, dict) else tools
    return [t for t in items or [] if isinstance(t, dict) and t.get("name")]


def _add_tools(doc: dict, tools: list[dict]) -> None:
    """도구 항목을 문서의 도구 목록(metadata.tools.components)에 더한다. (이름, 버전)이 같은 것은 한 번만 둔다. 항목이 없으면 문서는 그대로다."""
    if not tools:
        return
    listed = doc.setdefault("metadata", {}).setdefault("tools", {}).setdefault("components", [])
    seen = {(t.get("name"), t.get("version")) for t in listed if isinstance(t, dict)}
    for tool in tools:
        if (tool.get("name"), tool.get("version")) not in seen:
            seen.add((tool.get("name"), tool.get("version")))
            listed.append(copy.deepcopy(tool))
