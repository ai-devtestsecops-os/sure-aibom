"""CycloneDX 문서들을 하나로 합치고, 컴포넌트에 적어 둔 SPDX 출력에만 나가는 값을 Facts 로 옮긴다 (common/facts.py).

    merge_boms     문서 병합
    summary_text   다 만든 BOM 의 수를 적은 글

병합 키 (common/component.py 의 identity). 같은 키의 컴포넌트는 먼저 온 것을 두고, 없는 필드만 뒤 것에서 채운다.
    소프트웨어   purl
    모델         pkg:huggingface/ns/name@rev → 없으면 hashes → 없으면 (type, name, version)
    데이터셋     pkg:huggingface/datasets/… . 로컬 경로로 만든 것은 붙어 있는 bom-ref 그대로 (data:local/<이름>@)
    파일         경로 `file:/<path>`. syft 는 해시, cdxgen 은 purl(`?path=`)·`urn:file:ai:<path>` 로 내므로 다른 키로는 같은 파일이 두 번 남는다

bom-ref 를 병합 키로 다시 매기면서 따라 바꾸는 것:
    dependencies[]                 ref 와 dependsOn
    Facts                          컴포넌트에 적어 둔 역할과 시각 (옛 bom-ref 로 옮겨 담은 뒤 새 bom-ref 로 바꾼다)
    모델 카드의 datasets[].ref     맞는 데이터셋 컴포넌트로 잇고, 같은 참조가 겹치면 하나만 남긴다

루트 (metadata.component). root=(이름, 종류) 를 주면 만들고, 각 도구가 적은 metadata.component 는 버린다.
    종류             디렉터리 → application, 이미지 → container
    lifecycles       디렉터리 → pre-build (빌드 전 소스), 이미지 → post-build (빌드된 결과물). 도구가 적은 것은 버린다 (cdxgen 은 대상과 상관없이 pre-build 를 적는다)
    dependencies     각 도구가 자기 metadata.component 를 ref 로 쓴 행은 루트의 행이 된다. 루트는 아무도 의존하지 않는 컴포넌트에도 의존한다 (그래프 전체가 루트에서 닿는다)
                     ref 가 컴포넌트도 루트도 아닌 행(서비스 등)은 그대로 두되, 그 대상을 의존받는 것으로 치지 않는다

이미지의 OCI 라벨 → 루트의 필드. syft 가 metadata.properties 에 둔 syft:image:labels:org.opencontainers.image.* (OCI image-spec annotations.md 의 미리 정한 키).
    version, description       version, description
    licenses                   licenses (SPDX 식이면 expression)
    vendor, authors            supplier, authors
    source (+ revision)        externalReferences 의 vcs
    url, documentation         externalReferences 의 website, documentation
    base.name (+ base.digest)  pedigree.ancestors (베이스 이미지)
    created                    Facts 의 builtTime (CycloneDX 에는 자리가 없어 SPDX 출력에만 적힌다)
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Iterable

from ..utils.counts import plural
from .common.component import CDX_SPEC_VERSION, fill_missing, groups, identity
from .common.facts import Facts, move_notes
from .common.licenses import license_entry
from .common.stage import stage

ROOT_TYPE_BY_KIND = {"directory": "application", "image": "container"}   # 대상의 종류 → 루트 컴포넌트의 type
LIFECYCLE_BY_KIND = {"directory": "pre-build", "image": "post-build"}   # 대상의 종류 → metadata.lifecycles 의 phase (CycloneDX 가 미리 정한 값)
IMAGE_LABEL_PREFIX = "syft:image:labels:"   # syft 가 이미지 라벨을 적는 metadata.properties 이름의 앞부분
OCI = "org.opencontainers.image."           # OCI 가 미리 정한 라벨 키의 앞부분
_SPDX_OPERATOR = (" AND ", " OR ", " WITH ", "(")   # 있으면 라이선스 id 하나가 아니라 SPDX 식인 글자


def merge_boms(docs: Iterable[dict | None], root: tuple[str, str] | None = None) -> tuple[dict, Facts]:
    """문서들을 하나로 합치고 단계 줄을 찍은 뒤 (합친 문서, Facts) 를 돌려준다. None 인 문서는 빼고 합친다.
        root    대상의 (이름, 종류). 주면 metadata.component 를 만든다
    Facts 에는 컴포넌트에 적어 둔 역할과 시각을 옮겨 담고 (그 프로퍼티는 합친 문서에 남기지 않는다), 이미지의 created 라벨을 루트의 builtTime 으로 적는다."""
    docs = [doc for doc in docs if doc is not None]
    facts = Facts()
    components: dict[str, dict] = {}
    ref_map: dict[str, str] = {}          # 원래 bom-ref → 병합 키
    dependencies: dict[str, set[str]] = {}
    tools: dict[tuple, dict] = {}
    formulation: list[dict] = []
    services: list[dict] = []
    producer_roots: set[str] = set()      # 각 문서 metadata.component 의 bom-ref (병합 뒤에는 없어진다)

    for doc in docs:
        producer_root = ((doc.get("metadata") or {}).get("component") or {}).get("bom-ref")
        if producer_root:
            producer_roots.add(producer_root)
        for comp in _walk_components(doc.get("components") or []):
            comp = dict(comp)
            key = identity(comp)
            old_ref = comp.get("bom-ref")
            if old_ref:
                ref_map[old_ref] = key
            move_notes(comp, old_ref or key, facts)
            comp.pop("components", None)
            if key in components:
                fill_missing(components[key], comp)
            else:
                components[key] = comp

        for dep in doc.get("dependencies") or []:
            dependencies.setdefault(dep.get("ref"), set()).update(dep.get("dependsOn") or [])

        for tool in (doc.get("metadata") or {}).get("tools", {}).get("components", []) or []:
            tools.setdefault((tool.get("name"), tool.get("version")), tool)

        formulation.extend(doc.get("formulation") or [])
        services.extend(doc.get("services") or [])

    for key, comp in components.items():
        comp["bom-ref"] = key

    root_comp = _root_component(*root, _image_labels(docs), facts) if root is not None else None
    root_key = root_comp["bom-ref"] if root_comp else None
    if root_key:
        for ref in producer_roots:            # 도구의 루트 행은 새 루트의 행이 된다 (컴포넌트이기도 하면 컴포넌트가 이긴다)
            ref_map.setdefault(ref, root_key)

    def remap(ref: str) -> str:
        """옛 bom-ref 를 병합 키로 바꾼다. 모르는 참조는 그대로다."""
        return ref_map.get(ref, ref)

    facts.repoint_all(ref_map)            # 옛 bom-ref 로 옮겨 담은 기록을 새 bom-ref 로 바꾼다

    # 컴포넌트 안에서 다른 컴포넌트를 가리키는 참조를 따라 바꾼다: modelCard.modelParameters.datasets[].ref (모델 → 데이터셋).
    # cdxgen 은 이 ref 를 데이터셋 컴포넌트의 bom-ref 가 아닌 purl 문자열로 써서 원본부터 끊겨 있다.
    # 그래서 바꿔도 안 풀리면 이름·URL·의존 관계로 데이터셋 컴포넌트를 찾아 잇고, 같은 참조가 겹치면 하나만 남긴다.
    merged_deps_preview = {remap(r): {remap(t) for t in ts} for r, ts in dependencies.items()}
    for comp in components.values():
        params = (comp.get("modelCard") or {}).get("modelParameters") or {}
        entries = params.get("datasets") or []
        kept: list = []
        refs: set[str] = set()
        for entry in entries:
            if isinstance(entry, dict) and entry.get("ref"):
                ref = remap(entry["ref"])
                if ref not in components:
                    ref = _resolve_dataset_ref(entry["ref"], comp["bom-ref"], components, merged_deps_preview) or ref
                if ref in refs:
                    continue
                refs.add(ref)
                entry["ref"] = ref
            kept.append(entry)
        if len(kept) != len(entries):
            params["datasets"] = kept

    merged_deps: dict[str, set[str]] = {}
    for ref, targets in dependencies.items():
        r = remap(ref)
        merged_deps.setdefault(r, set()).update(remap(t) for t in targets)

    tools["sure-aibom"] = {"type": "application", "name": "sure-aibom", "version": _version()}

    if root_key:
        # 루트는 아무도 의존하지 않는 컴포넌트에 의존한다 (ref 가 컴포넌트나 루트인 행만 센다)
        depended = {t for r, targets in merged_deps.items() if r in components or r == root_key for t in targets}
        top = {key for key in components if key not in depended and key != root_key}
        if top or root_key in merged_deps:
            merged_deps.setdefault(root_key, set()).update(top)
            merged_deps = {root_key: merged_deps[root_key], **{r: t for r, t in merged_deps.items() if r != root_key}}

    dependencies_out = [
        {"ref": r, "dependsOn": sorted(t for t in targets if t in components or t in merged_deps)}
        for r, targets in merged_deps.items()
    ]
    metadata: dict = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    if root is not None and root[1] in LIFECYCLE_BY_KIND:
        metadata["lifecycles"] = [{"phase": LIFECYCLE_BY_KIND[root[1]]}]
    metadata["tools"] = {"components": list(tools.values())}
    if root_comp:
        metadata["component"] = root_comp

    merged = {
        "bomFormat": "CycloneDX",
        "specVersion": CDX_SPEC_VERSION,
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": metadata,
        "components": list(components.values()),
        "services": services,
        "dependencies": dependencies_out,
        "formulation": formulation,
    }
    stage("Merging BOMs", _merge_text(merged))
    return merged, facts


def _merge_text(doc: dict) -> str:
    """단계 줄에 적을 글을 돌려준다. 합친 문서의 컴포넌트 수다 (12 components)."""
    return plural(len(doc["components"]), "component")


def summary_text(doc: dict) -> str:
    """다 만든 BOM 의 수를 적은 글을 돌려준다. 컴포넌트 수와 묶음별 수, 의존 관계 수다
    (16 components: 4 packages, 5 models, 4 datasets, 3 files; 5 dependencies)."""
    return (f"{plural(len(doc['components']), 'component')}: {groups(doc)}; "
            f"{plural(len(doc['dependencies']), 'dependency', 'dependencies')}")


def _resolve_dataset_ref(ref: str, model_key: str, components: dict[str, dict], deps: dict[str, set[str]]) -> str | None:
    """끊긴 모델 카드의 datasets[].ref 가 가리킬 데이터셋 컴포넌트의 키를 돌려준다. 못 찾으면 None 이다.
        1) ref 의 경로 끝(datasets/bookcorpus, bookcorpus)이 type=data 컴포넌트의 group/name, data[].name, contents.url 과 맞으면 그것
        2) 없으면 그 모델이 의존하는 data 컴포넌트가 하나뿐일 때 그것"""
    path = ref.split("?", 1)[0].split("pkg:huggingface/", 1)[-1].strip("/")
    tails = {path, path.rsplit("/", 1)[-1]}
    datasets = {k: c for k, c in components.items() if c.get("type") == "data"}
    for key, c in datasets.items():
        names = {f"{c.get('group', '')}/{c.get('name', '')}".strip("/"), c.get("name", "")}
        for d in c.get("data") or []:
            names.add(d.get("name", ""))
            url = (d.get("contents") or {}).get("url") or ""
            names.add(url.rstrip("/").rsplit("/datasets/", 1)[-1] if "/datasets/" in url else url)
        if tails & names:
            return key
    linked = [t for t in deps.get(model_key, set()) if t in datasets]
    return linked[0] if len(linked) == 1 else None


def _walk_components(components: Iterable[dict]):
    """컴포넌트와 그 안에 든 컴포넌트(components)를 차례로 낸다."""
    for c in components:
        yield c
        yield from _walk_components(c.get("components") or [])


def _root_component(name: str, kind: str, labels: dict[str, str], facts: Facts) -> dict:
    """대상의 루트 컴포넌트(metadata.component)를 만든다. bom-ref 는 이름과 종류로만 정해, 같은 대상이면 늘 같다 (라벨의 version 은 넣지 않는다).
        labels   이미지의 OCI 라벨 (키 → 값)
        facts    created 라벨을 루트의 builtTime 으로 적을 곳"""
    comp = {"type": ROOT_TYPE_BY_KIND.get(kind, "application"), "name": name}
    comp["bom-ref"] = identity(comp)
    if labels:
        _apply_image_labels(comp, labels)
        facts.set_time(comp["bom-ref"], "builtTime", labels.get(OCI + "created"))
    return comp


def _apply_image_labels(comp: dict, labels: dict[str, str]) -> None:
    """이미지의 OCI 라벨을 루트 컴포넌트의 필드로 옮긴다 (머리 설명의 표)."""
    def label(key: str) -> str | None:
        """OCI 라벨의 값을 돌려준다. 없거나 비어 있으면 None 이다."""
        value = labels.get(OCI + key)
        return value.strip() if isinstance(value, str) and value.strip() else None

    if label("version"):
        comp["version"] = label("version")
    if label("description"):
        comp["description"] = label("description")
    if label("vendor"):
        comp["supplier"] = {"name": label("vendor")}
    if label("authors"):
        comp["authors"] = [{"name": label("authors")}]
    expression = label("licenses")
    if expression:
        comp["licenses"] = ([{"expression": expression}] if any(op in expression for op in _SPDX_OPERATOR)
                            else [license_entry(expression)])
    refs = []
    if label("source"):
        refs.append({"type": "vcs", "url": label("source"), **({"comment": f"revision: {label('revision')}"} if label("revision") else {})})
    for key, kind in (("url", "website"), ("documentation", "documentation")):
        if label(key):
            refs.append({"type": kind, "url": label(key)})
    if refs:
        comp["externalReferences"] = refs
    base = label("base.name")
    if base:
        ancestor = {"type": "container", "name": base}
        digest = label("base.digest") or ""
        if digest.startswith("sha256:") and len(digest) == 71:
            ancestor["hashes"] = [{"alg": "SHA-256", "content": digest[len("sha256:"):]}]
        comp["pedigree"] = {"ancestors": [ancestor]}


def _image_labels(docs: list[dict]) -> dict[str, str]:
    """문서들의 metadata.properties 에서 syft 가 적은 이미지 라벨을 모아 돌려준다 (키 → 값). 같은 키는 먼저 나온 값을 쓴다."""
    labels: dict[str, str] = {}
    for doc in docs:
        for p in (doc.get("metadata") or {}).get("properties") or []:
            name, value = p.get("name"), p.get("value")
            if isinstance(name, str) and name.startswith(IMAGE_LABEL_PREFIX) and isinstance(value, str):
                labels.setdefault(name[len(IMAGE_LABEL_PREFIX):], value)
    return labels


def _version() -> str:
    """sure-aibom 의 버전을 돌려준다."""
    from .. import __version__
    return __version__
