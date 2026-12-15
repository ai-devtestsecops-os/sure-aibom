"""CycloneDX 컴포넌트를 알아보고, 합치고, 묶어 세는 상수와 함수.

    identity           컴포넌트의 병합 키
    fill_missing       없는 필드만 채우기
    hub_model_id       허브 모델의 id
    is_dataset         D-BOM 으로 세는 컴포넌트인가
    hf_dataset_id_of   허브 데이터셋의 id
    groups             컴포넌트를 packages, models, datasets, files, other 로 묶어 센 글 ("4 packages, 1 file")

병합 키는 컴포넌트에 따라 다르다. 위에서부터 먼저 맞는 것을 쓴다.
    로컬 데이터셋     bom-ref 그대로 (data:local/…). 이름이 같은 폴더 둘은 bom-ref 로만 구분되어, 이름으로 키를 만들면 하나로 합쳐진다
    파일             file:/<경로>
    purl 이 있음     purl
    해시가 있음      hash:<알고리즘>:<값>
    그 밖            <type>:<group>/<name>@<version>

허브 모델은 purl 이 pkg:huggingface/<ns>/<name> 인 모델 컴포넌트 가운데 로컬 모델 파일(README.md, config.json, adapter_config.json,
Modelfile, *.gguf, *.safetensors)에서 찾은 것이 아닌 것이다. 로컬 폴더는 그 파일들이 근거다 (config 의 _name_or_path 는 베이스 모델
이름일 수 있어 허브 값이 그 모델의 것이 아닐 수 있다). id 는 <ns>/<name> 이고 리비전은 뺀다 (두 도구가 버전 표기를 달리 한다).
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

# ── CycloneDX 문서의 버전 ────────────────────────────────────────────────────
CDX_SPEC_VERSION = "1.7"                  # 도구에 내게 하는 문서와 합친 문서의 CycloneDX 버전

# ── component.type 값 ────────────────────────────────────────────────────────
MODEL_TYPE = "machine-learning-model"     # 모델
FILE_TYPE = "file"                        # 파일
DATA_TYPE = "data"                        # 데이터
DATASET_KIND = "dataset"                  # data[].type 의 다섯 값 가운데 D-BOM 으로 세는 것

# ── 허브 모델 purl 과 로컬 모델 파일의 모양 ───────────────────────────────────────
_HF_PURL = re.compile(r"^pkg:huggingface/(?P<ns>[^/@]+)/(?P<name>[^/@]+)(?:@[^?#]+)?")           # 허브 모델의 purl (pkg:huggingface/<ns>/<name>[@<리비전>])
LOCAL_MODEL_FILES = frozenset({"readme.md", "config.json", "adapter_config.json", "modelfile"})   # 로컬 모델 파일의 이름 (소문자)
LOCAL_MODEL_SUFFIXES = (".gguf", ".safetensors")                                                  # 로컬 모델 파일의 이름 끝
AI_FILE_REF_PREFIX = "urn:file:ai:"       # cdxgen 이 AI 파일(gguf, Modelfile 등)에 붙이는 bom-ref 의 앞머리
LOCAL_DATASET_REF_PREFIX = "data:local/"  # 로컬 경로로 준 데이터셋의 bom-ref 의 앞머리

# ── 허브 id 와 허브 데이터셋 주소의 모양 ────────────────────────────────────────
HF_ID = re.compile(r"^[A-Za-z0-9][\w.-]*(?:/[A-Za-z0-9][\w.-]*)?$")   # 허브 id 의 모양 (<name>, <owner>/<name>). 모델과 데이터셋이 같다
HF_DATASET_PURL_PREFIX = "pkg:huggingface/datasets/"   # 허브 데이터셋 purl 의 앞머리. 뒤에 id 가 온다
HF_DATASET_PURL = re.compile(rf"^{re.escape(HF_DATASET_PURL_PREFIX)}(?P<id>[^@?#]+)")       # 허브 데이터셋의 purl
HF_DATASET_URL = re.compile(r"^https?://huggingface\.co/datasets/(?P<id>[^?#]+?)/?$")        # 허브 데이터셋의 주소

# ── 묶어 세기 ────────────────────────────────────────────────────────────────
_GROUP_ORDER = ("packages", "models", "datasets", "files", "other")                                                # 묶음의 이름. 적는 순서대로
_SINGULAR = {"packages": "package", "models": "model", "datasets": "dataset", "files": "file", "other": "other"}   # 묶음의 이름 → 하나일 때의 낱말

# ── 규제 필드로 옮기기 전의 값을 담는 프로퍼티 이름 ─────────────────────────────
INTERNAL_PREFIX = "aibom-internal:dataset:"                       # 데이터셋의 값을 담는 프로퍼티 이름의 앞머리 (정의서의 키에서 앞머리만 다르다)
INTERNAL_MODEL_PREFIX = "aibom-internal:model:"                   # 모델의 값을 담는 프로퍼티 이름의 앞머리. 규제 필드로 옮긴 뒤 지운다
# 하이퍼파라미터: JSON 객체 문자열(키마다 한 항목) 다음에, 키가 아직 없을 때만 개별 프로퍼티
HYPERPARAMETER_JSON = "genai:aibom:modelcard:hyperparameter"
HYPERPARAMETER_BY_PROPERTY: dict[str, str] = {
    "genai:aibom:modelcard:vocabSize": "vocab_size",
    "genai:aibom:modelcard:embeddingLength": "embedding_length",
    "genai:aibom:modelcard:blockCount": "block_count",
    "genai:aibom:modelcard:attentionHeadCount": "attention_head_count",
    "genai:aibom:modelcard:attentionHeadCountKV": "attention_head_count_kv",
    "genai:aibom:modelcard:feedForwardLength": "feed_forward_length",
    "genai:aibom:modelcard:ropeDimensionCount": "rope_dimension_count",
}


# ── 병합 ─────────────────────────────────────────────────────────────────────

def identity(component: dict) -> str:
    """컴포넌트의 병합 키를 돌려준다 (머리 설명의 표)."""
    ref = component.get("bom-ref") or ""
    if ref.startswith(LOCAL_DATASET_REF_PREFIX):
        return ref
    if component.get("type") == FILE_TYPE:
        path = _file_path_of(component)
        if path:
            return f"file:/{path.lstrip('/')}"
    purl = component.get("purl")
    if purl:
        return purl
    hashes = component.get("hashes") or []
    for h in hashes:
        if h.get("alg") in ("SHA-256", "SHA-512", "SHA-1") and h.get("content"):
            return f"hash:{h['alg']}:{h['content']}"
    return f"{component.get('type', 'component')}:{component.get('group', '')}/{component.get('name', '')}@{component.get('version', '')}"


def _file_path_of(component: dict) -> str | None:
    """파일 컴포넌트의 경로를 돌려준다. 경로가 없으면 None 이다. 경로를 둔 곳은 도구마다 다르다.
        cdxgen 의 이미지 스캔   purl 의 `path=`
        cdxgen 의 AI 파일       bom-ref `urn:file:ai:<path>`
        syft                    name (디렉터리 스캔은 스캔 루트 기준, 이미지는 이미지 안의 절대경로)"""
    purl = component.get("purl") or ""
    if "?" in purl:
        for pair in urlsplit(purl).query.split("&"):
            key, _, value = pair.partition("=")
            if key == "path" and value:
                return unquote(value)
    ref = component.get("bom-ref") or ""
    if ref.startswith(AI_FILE_REF_PREFIX) and len(ref) > len(AI_FILE_REF_PREFIX):
        return ref[len(AI_FILE_REF_PREFIX):]
    return component.get("name") or None


def fill_missing(base: dict, extra: dict) -> None:
    """base 에 없는 키만 extra 에서 채운다. properties 와 externalReferences 는 합친다 (같은 항목은 한 번만)."""
    for k, v in extra.items():
        if k not in base:
            base[k] = v
    for list_key, dedupe_key in (("properties", lambda p: (p.get("name"), p.get("value"))),
                                 ("externalReferences", lambda r: (r.get("type"), r.get("url")))):
        if list_key in extra:
            seen = {dedupe_key(x) for x in base.get(list_key, [])}
            merged = list(base.get(list_key, []))
            for x in extra[list_key]:
                if dedupe_key(x) not in seen:
                    merged.append(x)
                    seen.add(dedupe_key(x))
            if merged:
                base[list_key] = merged


# ── 허브 모델 ─────────────────────────────────────────────────────────────────

def hub_model_id(component: dict) -> str | None:
    """허브 모델의 id 를 돌려준다 (머리 설명). 허브 모델이 아니거나 로컬 모델 파일에서 찾은 모델이면 None 이다."""
    hf_id = _hf_id_of(component)
    if hf_id is None:
        return None
    for occurrence in (component.get("evidence") or {}).get("occurrences") or []:
        location = occurrence.get("location") if isinstance(occurrence, dict) else None
        if isinstance(location, str):
            name = PurePosixPath(location.split("#", 1)[0].replace("\\", "/")).name.lower()
            if name in LOCAL_MODEL_FILES or name.endswith(LOCAL_MODEL_SUFFIXES):
                return None
    return hf_id


def _hf_id_of(component: dict) -> str | None:
    """purl 이 허브 모델의 것인 모델 컴포넌트의 id (<ns>/<name>). 아니면 None 이다."""
    m = _HF_PURL.match(component.get("purl") or "")
    if not m or component.get("type") != "machine-learning-model":
        return None
    return f"{m['ns']}/{m['name']}"


# ── 데이터셋 ──────────────────────────────────────────────────────────────────

def is_dataset(comp: dict) -> bool:
    """D-BOM 으로 세는 컴포넌트인가. type=data 이고, data[] 에 dataset 항목이 있거나 허브 데이터셋 id 가 있는 것이다.
    type=data 만으로는 알 수 없다 (cdxgen 은 이미지의 apt 저장소 설정도 data[] 없는 type=data 로 낸다)."""
    if comp.get("type") != DATA_TYPE:
        return False
    return any(d.get("type") == DATASET_KIND for d in comp.get("data") or []) or hf_dataset_id_of(comp) is not None


def hf_dataset_id_of(comp: dict) -> str | None:
    """type=data 컴포넌트의 허브 데이터셋 id 를 돌려준다. 없으면 None 이다. 위에서부터 먼저 있는 것을 쓴다.
        purl                         pkg:huggingface/datasets/<id>
        data[].name                  datasets/<id> (cdxgen 이 모델 카드의 이름만 있는 id 를 이렇게 적는다)
        group 이 datasets 인 name     cdxgen 이 owner/name 을 group 과 name 으로 나눈 것
        주소                          data[].contents.url 이나 externalReferences 의 허브 데이터셋 주소
                                     (코드의 huggingface.co/datasets 링크로 만든 것은 externalReferences 에만 주소가 있다)"""
    if comp.get("type") != DATA_TYPE:
        return None
    m = HF_DATASET_PURL.match(comp.get("purl") or "")
    if m:
        return m["id"].strip("/")
    for d in comp.get("data") or []:
        name = d.get("name") or ""
        if name.startswith("datasets/") and HF_ID.match(name[len("datasets/"):]):
            return name[len("datasets/"):]
    if comp.get("group") == "datasets" and comp.get("name") and HF_ID.match(comp["name"]):
        return comp["name"]
    urls = [(d.get("contents") or {}).get("url") for d in comp.get("data") or []]
    urls += [r.get("url") for r in comp.get("externalReferences") or [] if isinstance(r, dict)]
    for url in urls:
        m = HF_DATASET_URL.match(url) if isinstance(url, str) else None
        if m and HF_ID.match(hf_id := m["id"].removeprefix("datasets/")):
            return hf_id
    return None


# ── 묶어 세기 ─────────────────────────────────────────────────────────────────

def groups(doc: dict, skip: tuple[str, ...] = ()) -> str:
    """문서의 컴포넌트를 묶어 센 글을 돌려준다 ("4 packages, 1 file"). 0 인 묶음과 skip 에 든 묶음은 뺀다. 하나도 없으면 "nothing found" 다."""
    counts = dict.fromkeys(_GROUP_ORDER, 0)
    for c in doc.get("components") or []:
        counts[_group_of(c)] += 1
    parts = [f"{n} {_SINGULAR[g] if n == 1 else g}" for g, n in counts.items() if n and g not in skip]
    return ", ".join(parts) or "nothing found"


def _group_of(comp: dict) -> str:
    """컴포넌트가 드는 묶음의 이름을 돌려준다.
        models     type 이 machine-learning-model
        files      type 이 file
        datasets   type 이 data 이고 데이터셋인 것
        other      type 이 data 이고 데이터셋이 아닌 것 (cdxgen 의 apt 저장소 설정)
        packages   그 밖의 type (library, application, operating-system …)"""
    kind = comp.get("type")
    if kind == "machine-learning-model":
        return "models"
    if kind == "file":
        return "files"
    if kind == "data":
        return "datasets" if is_dataset(comp) else "other"
    return "packages"
