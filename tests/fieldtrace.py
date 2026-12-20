"""sure-aibom scan 을 단계마다 가로채, 최종 BOM 의 값 하나하나가 어느 도구에서 왔는지 따라간다 (tests/test_fields.py 가 쓴다).

단계와 출처 (service 가 부르는 순서):
    _run_syft · _run_cdxgen    도구 출력 (engine/syft.py, engine/cdxgen.py 의 정리까지 끝난 것)을 원본으로 둔다. cdxgen 문서는 병합 앞의
                             단계들이 제자리에서 고치므로, 받은 때부터 값마다 출처(cdxgen)를 달아 따라간다
    discover_services · generate_dbom · enrich_local_models · enrich_hub_models    새 값은 sure-aibom
    enrich_with_owasp_aibom_generator    새 값(modelCard.properties 의 규제 필드 원본, 도구 목록에 더한 자기 항목)은 OWASP aibom-generator
    merge                    값마다, 병합 키가 같은 syft 원본 컴포넌트의 같은 자리에 같은 값이 있으면 syft, 병합 키가 같은 cdxgen 문서
                             컴포넌트에 있던 값이면 거기서 따라온 출처, 둘 다 아니면 sure-aibom.
                             컴포넌트 bom-ref 는 병합 키라 sure-aibom. 문서 머리·metadata.component 는 sure-aibom 이 쓰고, 그 가운데
                             이미지 OCI 라벨에서 옮긴 자리는 syft. metadata.tools · services 는 같은 자리에 같은 값을 낸 도구,
                             dependencies 는 그 관계를 낸 도구 (병합 키로 바꿔 비교)
    place_regulation_fields (form)          새 값은 그 자리를 채우는 원본 키 가운데 같은 값을 가진, 소비된 프로퍼티의 도구 (같으면 OWASP > cdxgen > sure-aibom)
값 단위 규칙: 단계 뒤의 값이 단계 앞에도 있던 값이면 앞의 출처를 잇고, 새 값이면 그 단계의 도구가 출처다.
컴포넌트는 단계 사이에서 같은 dict 가 제자리에서 바뀌므로 숨은 표지(MARK)로 단계 전후를 맞춘다. 표지는 출력 직전에 뗀다.

자리 경로는 인스턴스 JSON 경로에서 배열 번호를 뺀 것이다 (components.modelCard.modelParameters.task). 필드 탐색기의
CycloneDX 트리 경로(sitePath)와 같은 모양이다.
SPDX 쪽(spdx_site_sources)은 최종 문서를 --format spdx --spec v0.6 과 같게 바꾼 뒤, 요소의 값마다 그 요소가 된 컴포넌트의 CycloneDX 값
(같은 값, 열거값 대응, 이어 붙인 문자열은 풀어서)을 찾아 그 도구를 잇고, 못 찾으면 변환기(sure-aibom)다. 자리는 "클래스.속성" 이다.
"""
from __future__ import annotations

import copy
import json
from collections import defaultdict
from pathlib import PurePosixPath

import sure_aibom.cli as cli
import sure_aibom.engine.cdxgen as cdxgen_engine
import sure_aibom.engine.syft as syft_engine
import sure_aibom.service.scan_service as scan_service
from sure_aibom.engine.common.component import (HYPERPARAMETER_BY_PROPERTY, INTERNAL_MODEL_PREFIX, INTERNAL_PREFIX, LOCAL_MODEL_FILES,
                                                LOCAL_MODEL_SUFFIXES, identity)
from sure_aibom.engine.merge import _walk_components

MARK = "\x00mark"
SYFT, CDXGEN, OWASP, CLI = "syft", "cdxgen", "OWASP aibom-generator", "sure-aibom"
TOOL_ORDER = (SYFT, CDXGEN, OWASP, CLI)
PRIORITY = (OWASP, CDXGEN, CLI)
ROOT_FROM_CLI = ("metadata.component.type", "metadata.component.name", "metadata.component.bom-ref")
# typed 자리 → 그 자리를 채우는 원본 키 (form.py 와 같은 규칙). 목록에 없는 자리는 모든 원본과 맞춰 본다
SOURCES_BY_TARGET = (
    ("hyperparameters", ("genai:aibom:modelcard:hyperparameter", *HYPERPARAMETER_BY_PROPERTY, INTERNAL_MODEL_PREFIX + "hyperparameters:")),
    ("parameterCount", ("safetensors_total_parameters", "cdx:ai:parameterCount", INTERNAL_MODEL_PREFIX + "parameterCount")),
    ("maxSize", ("genai:aibom:modelcard:contextLength", "cdx:ai:contextWindow", INTERNAL_MODEL_PREFIX + "maxSize")),
    ("technicalRequirements", ("owasp:aibom:distribution:runtimeRequirement", "cdx:ai:runtime")),
    ("data.", (INTERNAL_PREFIX,)),
)


def leaves(value, path: str = "") -> list[tuple[str, str]]:
    """(자리 경로, 값의 JSON) 목록. 빈 문자열과 null 은 값이 아니다."""
    out = []
    if isinstance(value, dict):
        for k, v in value.items():
            if k != MARK:
                out += leaves(v, f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for v in value:
            out += leaves(v, path)
    elif value is not None and value != "":
        out.append((path, json.dumps(value, sort_keys=True, ensure_ascii=False)))
    return out


def grouped(pairs) -> dict[str, list[str]]:
    out = defaultdict(list)
    for path, value in pairs:
        out[path].append(value)
    return out


def doc_part(doc: dict) -> dict:
    return {k: v for k, v in doc.items() if k != "components"}


def props_of(comp: dict) -> list[tuple]:
    return [(p.get("name"), p.get("value")) for p in (comp.get("properties") or []) + ((comp.get("modelCard") or {}).get("properties") or [])]


class Tracker:
    def __init__(self) -> None:
        self.n = 0
        self.facts = None            # SPDX 출력에만 나가는 값 (common/facts.py). merge 가 돌려준 것을 둔다
        self.attr: dict = {}         # 표지 → {자리: {값: {도구}}}, "doc" → 문서 자리
        self.raw: dict[str, dict] = {}
        self.followed: set[str] = set()                 # 받은 때부터 값마다 출처를 따라가는 문서의 도구 (병합 앞에서 고쳐지는 cdxgen 문서)
        self.tool_owner: dict[str, set[str]] = {}       # 병합 앞에서 도구 목록에 더해진 항목(JSON) → 그 항목을 낸 도구

    def mark_all(self, doc: dict) -> None:
        for comp in doc.get("components") or []:
            if MARK not in comp:
                self.n += 1
                comp[MARK] = self.n

    def snapshot(self, doc: dict) -> dict:
        snap = {"doc": grouped(leaves(doc_part(doc)))}
        for comp in doc.get("components") or []:
            snap[comp[MARK]] = grouped(leaves(comp))
        return snap

    def follow(self, doc: dict, tool: str) -> None:
        """도구가 낸 문서의 값마다 그 도구를 출처로 단다. 이 문서는 병합 앞의 단계들이 고치고, stage 가 그 출처를 이어 간다."""
        self.followed.add(tool)
        self.mark_all(doc)
        self.attr = {mark: {path: {v: {tool} for v in values} for path, values in paths.items()} for mark, paths in self.snapshot(doc).items()}

    def before_merge(self, docs: list[dict]) -> dict:
        """병합 키 → 그 키로 병합될, 따라가던 컴포넌트들의 출처 ({자리: {값: {도구}}}). 병합이 쓰는 것과 같은 키다."""
        by_key = defaultdict(list)
        for doc in docs:
            for c in _walk_components(doc.get("components") or []):
                if MARK in c:
                    by_key[identity(c)].append(self.attr.get(c[MARK], {}))
        return by_key

    def after_merge(self, merged: dict, followed: dict) -> None:
        by_key = defaultdict(list)
        for tool, raw in self.raw.items():
            if tool in self.followed:                   # 이 문서의 값은 followed 로 따라온 출처를 쓴다
                continue
            for c in _walk_components(raw.get("components") or []):
                by_key[identity(c)].append((tool, grouped(leaves(c))))
        self.mark_all(merged)
        attr: dict = {}
        for comp in merged["components"]:
            sources = by_key.get(comp["bom-ref"], [])
            earlier = followed.get(comp["bom-ref"], [])

            def tools_of(path: str, v: str) -> set[str]:
                if path == "bom-ref":
                    return {CLI}
                found = {t for t, g in sources if v in g.get(path, ())}
                for known in earlier:
                    found |= known.get(path, {}).get(v, set())
                return found or {CLI}
            attr[comp[MARK]] = {path: {v: tools_of(path, v) for v in values} for path, values in grouped(leaves(comp)).items()}
        self.attr = attr
        raw_docs = {t: grouped(leaves(doc_part(r))) for t, r in self.raw.items()}
        tool_entries: dict[tuple[str, str], set[str]] = defaultdict(set)      # 도구 목록은 항목 단위로 (sure-aibom 항목의 type 이 도구 항목과 값이 같다)
        for entry in ((merged.get("metadata") or {}).get("tools") or {}).get("components") or []:
            owners = ({t for t, r in self.raw.items() if entry in (((r.get("metadata") or {}).get("tools") or {}).get("components") or [])}
                      or self.tool_owner.get(json.dumps(entry, sort_keys=True, ensure_ascii=False)) or {CLI})
            for pair in leaves(entry, "metadata.tools.components"):
                tool_entries[pair] |= owners
        doc_attr = {}
        for path, values in grouped(leaves(doc_part(merged))).items():
            doc_attr[path] = {}
            for v in values:
                if path.startswith("dependencies."):
                    tools = self._dependency_tools(v)
                elif path.startswith("metadata.tools."):
                    tools = tool_entries.get((path, v), set())
                elif path.startswith("services."):
                    tools = {t for t, g in raw_docs.items() if v in g.get(path, ())}
                elif path.startswith("metadata.component.") and path not in ROOT_FROM_CLI:
                    tools = {SYFT}                                               # merge._apply_image_labels 가 syft 의 OCI 라벨에서 옮긴 자리
                else:
                    tools = set()
                doc_attr[path][v] = tools or {CLI}
        self.attr["doc"] = doc_attr

    def _dependency_tools(self, value: str) -> set[str]:
        tools = set()
        for tool, raw in self.raw.items():
            remap = {c.get("bom-ref"): identity(c) for c in _walk_components(raw.get("components") or [])}
            root = ((raw.get("metadata") or {}).get("component") or {}).get("bom-ref")
            for row in raw.get("dependencies") or []:
                for ref in [row.get("ref"), *(row.get("dependsOn") or [])]:
                    if ref != root and json.dumps(remap.get(ref, ref)) == value:
                        tools.add(tool)
        return tools

    def stage(self, doc: dict, run, tool_of):
        self.mark_all(doc)
        before_props = {c[MARK]: props_of(c) for c in doc.get("components") or []}
        out = run()
        self.mark_all(out)
        now = self.snapshot(out)
        consumed = {}
        for c in out.get("components") or []:
            after = set(props_of(c))
            consumed[c[MARK]] = [p for p in before_props.get(c[MARK], []) if p not in after]
        new = {}
        for mark, paths in now.items():
            old = self.attr.get(mark, {})
            new[mark] = {path: {v: (old.get(path, {}).get(v) or tool_of(path, v, consumed.get(mark, []))) for v in values}
                         for path, values in paths.items()}
        self.attr = new
        return out


def tool_entries(doc: dict) -> list[dict]:
    """문서의 도구 목록 항목 (사본)."""
    return copy.deepcopy(((doc.get("metadata") or {}).get("tools") or {}).get("components") or [])


def form_tool(path: str, value: str, consumed) -> set[str]:
    plain = str(json.loads(value))
    allowed = next((keys for target, keys in SOURCES_BY_TARGET if target in path), None)
    found = set()
    for name, raw in consumed:
        if not isinstance(name, str) or (allowed is not None and not name.startswith(allowed)):
            continue
        tool = (OWASP if name.startswith(("genai:aibom:", "owasp:aibom:")) or name == "safetensors_total_parameters"
                else CDXGEN if name.startswith("cdx:ai:") else CLI if name.startswith("aibom-internal:") else None)
        if tool is None:
            continue
        texts = {str(raw)}
        if name in HYPERPARAMETER_BY_PROPERTY:
            texts.add(HYPERPARAMETER_BY_PROPERTY[name])
        try:
            obj = json.loads(raw) if isinstance(raw, str) and raw.startswith("{") else None
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            texts |= {str(k) for k in obj} | {str(v) for v in obj.values()}
        if plain in texts:
            found.add(tool)
    return {next((t for t in PRIORITY if t in found), CLI)}


def traced_scan(argv: list[str]) -> tuple[dict, Tracker]:
    """cli.main(argv) 를 단계마다 가로채 돌린다. (최종 문서, Tracker) — 최종 문서의 컴포넌트에는 표지가 붙어 있다."""
    tracker = Tracker()
    # 단계는 service/scan_service.py 의 scan 이 부르고, scan 이 끝에 write_json 으로 문서를 파일에 쓴다.
    # home 은 바꿔 끼울 함수가 사는 모듈이다. syft 와 cdxgen 은 engine 의 단계 함수가 그 파일의 함수를 부르므로 그 파일에서, 나머지는 scan_service 에서 바꾼다
    home = {"_run_syft": syft_engine, "_run_cdxgen": cdxgen_engine}
    real = {n: getattr(home.get(n, scan_service), n) for n in ("_run_syft", "_run_cdxgen", "merge_boms", "discover_services", "generate_dbom", "enrich_local_models",
                                                  "enrich_hub_models", "enrich_with_owasp_aibom_generator", "place_regulation_fields", "write_json")}
    final: dict = {}

    def raw_of(name, tool):
        def run(target, workdir):
            doc = real[name](target, workdir)
            tracker.raw[tool] = copy.deepcopy(doc)
            if tool == CDXGEN:                          # 병합 앞의 단계들이 이 문서를 고친다
                tracker.follow(doc, tool)
            return doc
        return run

    def merge_boms(docs, root=None, **k):
        docs = [doc for doc in docs if doc is not None]
        followed = tracker.before_merge(docs)
        out, tracker.facts = real["merge_boms"](docs, root=root, **k)
        tracker.after_merge(out, followed)
        return out, tracker.facts

    def staged(name, tool_of):
        return lambda doc, *a, **k: tracker.stage(doc, lambda: real[name](doc, *a, **k), tool_of)

    def enrich_hub_models(doc, *a, **k):
        """문서와 같이 돌려주는 허브 응답과 닿는지 본 결과는 그대로 넘긴다."""
        rest: list = []

        def run():
            out, *others = real["enrich_hub_models"](doc, *a, **k)
            rest.extend(others)
            return out
        return (tracker.stage(doc, run, lambda *_: {CLI}), *rest)

    def enrich_with_owasp_aibom_generator(doc, *a, **k):
        """이 단계가 더하는 것은 규제 필드 원본과, 원본을 가져다 쓴 aibom-generator 가 자기를 적은 도구 항목뿐이라 새 값은 모두 OWASP 의 값이다."""
        before = tool_entries(doc)
        out = tracker.stage(doc, lambda: real["enrich_with_owasp_aibom_generator"](doc, *a, **k), lambda *_: {OWASP})
        # 도구 목록은 항목 단위로 본다 (merge 와 같다): 새로 더해진 항목의 칸은 값이 다른 항목과 같아도(type) 그 항목을 낸 도구의 것이다
        for entry in tool_entries(out):
            if entry not in before:
                tracker.tool_owner[json.dumps(entry, sort_keys=True, ensure_ascii=False)] = {OWASP}
                for path, v in leaves(entry, "metadata.tools.components"):
                    tracker.attr["doc"].setdefault(path, {}).setdefault(v, set()).add(OWASP)
        return out

    def write_json(doc, path):
        """표지가 붙은 문서는 남겨 두고, 파일로 쓸 문서에서는 표지를 뗀다."""
        final["doc"] = doc
        clean = copy.deepcopy(doc)
        for c in clean.get("components") or []:
            c.pop(MARK, None)
        return real["write_json"](clean, path)

    patched = dict(_run_syft=raw_of("_run_syft", SYFT), _run_cdxgen=raw_of("_run_cdxgen", CDXGEN), merge_boms=merge_boms,
                   discover_services=staged("discover_services", lambda *_: {CLI}),
                   generate_dbom=staged("generate_dbom", lambda *_: {CLI}), enrich_local_models=staged("enrich_local_models", lambda *_: {CLI}),
                   enrich_hub_models=enrich_hub_models, enrich_with_owasp_aibom_generator=enrich_with_owasp_aibom_generator,
                   place_regulation_fields=staged("place_regulation_fields", form_tool), write_json=write_json)
    try:
        for name, fn in patched.items():
            setattr(home.get(name, scan_service), name, fn)
        code = cli.main(argv)
    finally:
        for name, fn in real.items():
            setattr(home.get(name, scan_service), name, fn)
    assert code == 0, f"scan exited {code}"
    return final["doc"], tracker


def component_kind(comp: dict, tools: set[str]) -> str:
    kind = comp.get("type")
    if kind == "machine-learning-model":
        locations = [o.get("location") for o in (comp.get("evidence") or {}).get("occurrences") or [] if isinstance(o, dict)]
        names = [PurePosixPath(str(loc).split("#", 1)[0]).name.lower() for loc in locations if loc]
        return "모델(로컬 파일)" if any(n in LOCAL_MODEL_FILES or n.endswith(LOCAL_MODEL_SUFFIXES) for n in names) else "모델(코드 참조)"
    if kind == "data":
        return "데이터셋(로컬)" if str(comp.get("bom-ref") or "").startswith("data:local/") else "데이터셋(허브)"
    if kind == "file":
        return "파일"
    if kind == "operating-system":
        return "운영체제"
    if SYFT in tools:
        return "패키지"
    if any("huggingface.co/spaces/" in str(r.get("url")) for r in comp.get("externalReferences") or []):
        return "Space"
    return kind or "?"


def site_sources(doc: dict, tracker: Tracker) -> dict[str, set[tuple[str, str]]]:
    """최종 문서의 자리마다 {(도구, 대상 종류)}. 출처는 최종 문서에 남은 값만 본다 (출력 직전에 지운 properties 는 빠진다)."""
    out: dict[str, set] = defaultdict(set)
    doc_attr = tracker.attr.get("doc", {})
    for path, value in leaves(doc_part(doc)):
        kind = ("스캔 대상 (이미지 라벨)" if path.startswith("metadata.component.") and path not in ROOT_FROM_CLI
                else "스캔 대상" if path.startswith("metadata.component") else "도구 목록" if path.startswith("metadata.tools")
                else "서비스" if path.startswith("services") else "관계" if path.startswith("dependencies") else "문서")
        for tool in doc_attr.get(path, {}).get(value) or {CLI}:
            out[path].add((tool, kind))
    for comp in doc.get("components") or []:
        attr = tracker.attr.get(comp.get(MARK), {})
        pairs = leaves(comp)
        tools = {t for path, value in pairs for t in attr.get(path, {}).get(value) or ()}
        kind = component_kind(comp, tools)
        for path, value in pairs:
            for tool in attr.get(path, {}).get(value) or {CLI}:
                out[f"components.{path}"].add((tool, kind))
    return out


def as_rows(*site_maps: dict) -> list[dict]:
    """필드 탐색기 데이터: [{site, sources: [{tool, kinds}]}]. 자리 경로 순, 도구는 TOOL_ORDER 순, 종류는 가나다 순. 여러 스캔은 합친다."""
    merged: dict[str, set] = defaultdict(set)
    for sites in site_maps:
        for site, pairs in sites.items():
            merged[site] |= pairs
    rows = []
    for site in sorted(merged):
        by_tool = defaultdict(set)
        for tool, kind in merged[site]:
            by_tool[tool].add(kind)
        rows.append({"site": site, "sources": [{"tool": t, "kinds": sorted(by_tool[t])} for t in TOOL_ORDER if t in by_tool]})
    return rows


# ── SPDX ────────────────────────────────────────────────────────────────
SPDX_PREFIXES = ("ai_", "software_", "dataset_", "simplelicensing_", "extension_")
SPDX_SKIP = {"type", "spdxId", "@id", "creationInfo"}
LINEAGE = ("descendantOf", "hasVariant", "ancestorOf")
LICENSE_RELS = ("hasDeclaredLicense", "hasConcludedLicense")


def short_class(spdx_type: str) -> str:
    """ai_AIPackage → AIPackage (필드 탐색기 SPDX 트리의 클래스 이름)."""
    for prefix in SPDX_PREFIXES:
        if spdx_type.startswith(prefix):
            return spdx_type[len(prefix):]
    return spdx_type


def spdx_site_sources(doc: dict, tracker: Tracker) -> dict[str, set[tuple[str, str]]]:
    """SPDX 출력(--format spdx --spec v0.6)의 자리마다 {(도구, 대상 종류)}. 자리는 "클래스.속성" 이고 안에 든 객체(DictionaryEntry,
    Hash, ExternalRef, CdxPropertyEntry …)는 그 클래스의 자리로도 센다. 값마다 그 요소가 된 컴포넌트(확장의 bom-ref)의 CycloneDX
    값과 맞춰 도구를 잇는다: 같은 값, 열거값 대응(direct-download → directDownload 등), 이어 붙인 문자열은 풀어서. 못 찾으면
    변환기(sure-aibom)다. 공급자·작성자·라이선스 요소는 그것을 가리키는 컴포넌트로, 관계는 종류마다 CycloneDX 의 관계·계보·라이선스
    값으로, 루트의 builtTime 은 syft 가 읽은 이미지 라벨로 잇는다."""
    from sure_aibom.engine.spdx import AVAILABILITY, EXTERNAL_REF_TYPE, HASH_ALGORITHM, PRESENCE, PURPOSE_BY_TYPE, convert_to_spdx
    from sure_aibom.engine.common.facts import _normalize_time

    clean = copy.deepcopy(doc)
    for c in clean.get("components") or []:
        c.pop(MARK, None)
    graph = convert_to_spdx(clean, "v0.6", facts=tracker.facts)["@graph"]
    doc_attr = tracker.attr.get("doc", {})
    out: dict[str, set] = defaultdict(set)

    # bom-ref → (CycloneDX 값의 출처 {자리: {값: {도구}}}, 종류)
    contexts: dict[str, tuple[dict, str]] = {}
    for comp in doc.get("components") or []:
        attr = tracker.attr.get(comp.get(MARK), {})
        tools = {t for path, value in leaves(comp) for t in attr.get(path, {}).get(value) or ()}
        contexts[comp["bom-ref"]] = (attr, component_kind(comp, tools))
    root = (doc.get("metadata") or {}).get("component") or {}
    if root.get("bom-ref"):
        contexts[root["bom-ref"]] = ({p: v for p, v in doc_attr.items() if p.startswith("metadata.component")}, "스캔 대상")
    for svc in doc.get("services") or []:
        if svc.get("bom-ref"):
            contexts[svc["bom-ref"]] = ({p: v for p, v in doc_attr.items() if p.startswith("services")}, "서비스")
    tools_attr = {p: v for p, v in doc_attr.items() if p.startswith("metadata.tools")}
    label_times = {_normalize_time(p.get("value")) for p in ((tracker.raw.get(SYFT) or {}).get("metadata") or {}).get("properties") or []
                   if isinstance(p, dict)} - {None}

    def bom_ref_of(el: dict) -> str | None:
        for x in el.get("extension") or []:
            for p in x.get("extension_cdxProperty") or []:
                if p.get("extension_cdxPropName") == "bom-ref":
                    return p.get("extension_cdxPropValue")
        return None

    by_id = {e.get("spdxId") or e.get("@id"): e for e in graph}
    ctx_of: dict[str, tuple[dict, str]] = {}
    for el in graph:
        ref = bom_ref_of(el)
        if ref in contexts:
            ctx_of[el["spdxId"]] = contexts[ref]
    referrers: dict[str, list[tuple[dict, str]]] = defaultdict(list)     # 공급자·작성자·라이선스·계보 요소 → 그것을 가리키는 쪽의 출처
    for el in graph:
        ctx = ctx_of.get(el.get("spdxId"))
        if not ctx:
            continue
        for agent in [el.get("suppliedBy"), *(el.get("originatedBy") or [])]:
            if agent:
                referrers[agent].append(ctx)
    for rel in graph:
        if rel["type"] != "Relationship" or rel["relationshipType"] not in LICENSE_RELS + LINEAGE:
            continue
        ctx = ctx_of.get(rel["from"])
        if ctx:
            prefix = "licenses" if rel["relationshipType"] in LICENSE_RELS else "pedigree"
            narrowed = ({p: v for p, v in ctx[0].items() if p.split("metadata.component.")[-1].startswith(prefix)}, ctx[1])
            for to in rel["to"]:
                referrers[to].append(narrowed)

    reverse = [AVAILABILITY, PRESENCE, HASH_ALGORITHM, EXTERNAL_REF_TYPE, PURPOSE_BY_TYPE]

    def found_in(text: str, attr: dict) -> set[str]:
        cands = {text} | {k for m in reverse for k, v in m.items() if v == text}
        if text.startswith("version "):
            cands.add(text[len("version "):])
        found = {t for values in attr.values() for vjson, tools in values.items() if str(json.loads(vjson)) in cands for t in tools}
        if found:
            return found
        for sep in (", ", "; "):
            if sep in text:
                for piece in text.split(sep):
                    found |= found_in(piece.strip(), attr)
                if found:
                    return found
        return set()

    def pairs_for(text: str, ctxs: list[tuple[dict, str]]) -> set[tuple[str, str]]:
        pairs: set[tuple[str, str]] = set()
        for attr, kind in ctxs:
            pairs |= {(t, kind) for t in found_in(text, attr)}
        if not pairs:
            pairs = {(CLI, kind) for _, kind in ctxs} or {(CLI, "문서")}
        return pairs

    def add(sites: list[str], value, ctxs: list[tuple[dict, str]], fixed: set | None = None) -> None:
        if value in (None, "", [], {}):
            return
        pairs = fixed if fixed is not None else pairs_for(str(value), ctxs)
        for site in sites:
            out[site] |= pairs

    def walk(el: dict, cls: str, ctxs: list[tuple[dict, str]]) -> None:
        for key, value in el.items():
            if key in SPDX_SKIP:
                continue
            for item in (value if isinstance(value, list) else [value]):
                if key in ("suppliedBy", "originatedBy") and isinstance(item, str):        # 참조는 가리키는 요소의 이름으로 잇는다
                    add([f"{cls}.{key}"], (by_id.get(item) or {}).get("name") or item, ctxs)
                    continue
                if not isinstance(item, dict):
                    fixed = None
                    if key == "builtTime" and str(item) in label_times:
                        fixed = {(SYFT, "스캔 대상 (이미지 라벨)")}
                    add([f"{cls}.{key}"], item, ctxs, fixed)
                    continue
                nested = short_class(item.get("type", ""))
                for k2, v2 in item.items():
                    if k2 == "type":
                        continue
                    for leaf in (v2 if isinstance(v2, list) else [v2]):
                        if isinstance(leaf, dict):                                   # CdxPropertiesExtension 안의 항목들
                            inner = short_class(leaf.get("type", ""))
                            for k3, v3 in leaf.items():
                                if k3 != "type":
                                    add([f"{cls}.{key}", f"{nested}.{k2}", f"{inner}.{k3}"], v3, ctxs)
                        else:
                            add([f"{cls}.{key}", f"{nested}.{k2}"], leaf, ctxs)

    for el in graph:
        cls = short_class(el["type"])
        if cls == "Relationship":
            continue
        sid = el.get("spdxId")
        if sid in ctx_of:
            ctxs = [ctx_of[sid]]
        elif cls in ("CreationInfo", "SpdxDocument"):                                # 문서 머리의 값(timestamp, 루트 이름)만 맞춘다
            ctxs = [({p: v for p, v in doc_attr.items() if p.startswith("metadata.")}, "문서")]
        elif cls == "SoftwareAgent":
            ctxs = [({}, "문서")]
        elif cls == "Tool":
            ctxs = [(tools_attr, "도구 목록")]
        else:                                                                         # Organization, Agent, Person, LicenseExpression, 계보 요소
            ctxs = referrers.get(sid) or [({}, "문서")]
        walk(el, cls, ctxs)

    for rel in [e for e in graph if e["type"] == "Relationship"]:
        rtype = rel["relationshipType"]
        from_ctx = ctx_of.get(rel["from"])
        kind = from_ctx[1] if from_ctx else "문서"
        pairs: set[tuple[str, str]] = set()
        for to in rel["to"]:
            target = by_id.get(to) or {}
            if rtype == "dependsOn":
                tools = doc_attr.get("dependencies.dependsOn", {}).get(json.dumps(bom_ref_of(target)), set())
            elif rtype in LINEAGE and from_ctx:
                tools = found_in(str(target.get("name")), {p: v for p, v in from_ctx[0].items() if "pedigree" in p})
            elif rtype in LICENSE_RELS and from_ctx:
                expression = target.get("simplelicensing_licenseExpression") or ""
                text = target.get("name") if expression.startswith("LicenseRef-") and target.get("name") else expression
                tools = found_in(str(text), {p: v for p, v in from_ctx[0].items() if "licenses" in p})
            else:                                                                     # trainedOn·testedOn 은 수집 단계의 부가 기록
                tools = set()
            pairs |= {(t, kind) for t in tools} or {(CLI, kind)}
        for site in ("Relationship.relationshipType", "Relationship.from", "Relationship.to"):
            out[site] |= pairs
        if rel.get("comment"):
            add(["Relationship.comment"], rel["comment"], [from_ctx] if from_ctx else [({}, kind)])
    return out
