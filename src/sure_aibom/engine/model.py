"""모델 컴포넌트를 로컬 모델 파일과 Hub API 로 보강한다.

    enrich_local_models   로컬 모델 보강 (스캔 대상 안의 모델 파일에서 읽은 규제 필드 값)
    enrich_hub_models     허브 모델 보강 (Hub API 응답)

로컬 모델: 모델 컴포넌트의 evidence.occurrences 에 적힌 config.json 과 *.gguf 를 읽는다 (cdxgen 은 이 두 파일을 읽으면서 하이퍼파라미터만 버린다).
읽는 값은 규제 필드 둘뿐이다.
    hyperparameters   config.json (HuggingFace 형식) · *.gguf 헤더
    parameterCount    *.safetensors 헤더 (샤드는 합산) · *.gguf 텐서 정보
    이름              llama.cpp 의 이름 (block_count, embedding_length …). 계열마다 다른 키를 하나로 맞추고, OWASP aibom-generator 가
                      허브에서 채우는 이름과도 같아 한 모델에 두 이름이 들어가지 않는다
    *.safetensors     cdxgen 이 보지 않아 evidence 에 없다. config.json 과 같은 디렉터리에서 찾는다
    읽지 않는 것      가중치 (헤더·메타데이터만 읽는다), pickle 을 담은 파일 (.bin, .pt, .pth, .ckpt, .pkl),
                      규제 필드가 아닌 값 (아키텍처, 토크나이저, 양자화)
    컴포넌트          만들지 않는다 (가중치 파일만 있고 config.json·README 가 없는 폴더는 그대로)
    값을 두는 곳      aibom-internal:model:* 프로퍼티. form 이 고른 형태의 자리로 옮기며 지운다 (출력에는 남지 않는다)

허브 모델: 허브 모델(purl 이 pkg:huggingface/<ns>/<name> 이고 로컬 모델 파일에서 찾은 것이 아닌 모델. common/component.py 의 hub_model_id)마다
GET /api/models/<id> 응답을 받아 비어 있는 필드만 채운다. cdxgen 이 로컬 모델 카드에서 읽는 것과 같은 키·같은 규칙이다.
    version                                     sha (조회 시점의 main 커밋. 허브 데이터셋과 같은 규칙)
    licenses                                    cardData.license (other 면 license_name · license_link)
    description                                 cardData.model_description, 없으면 cardData.description
    supplier.name                               author (저장소 소유 계정)
    externalReferences                          distribution https://huggingface.co/<id>, documentation arxiv:<번호> 태그의 논문
    pedigree.ancestors · notes                  cardData.base_model (+ base_model_relation 을 notes 앞에 "Hugging Face relation: …" 로)
    modelCard.modelParameters.task              pipeline_tag, 없으면 model-index 의 task
                             .architectureFamily  config.model_type, 없으면 gguf.architecture
                             .modelArchitecture   config.architectures[0]
                             .inputs/outputs[].format   task 를 cdxgen 과 같은 표로 바꾼 것, 표에 없으면 widget 예시로
    modelCard.quantitativeAnalysis.performanceMetrics   model-index 결과의 metrics (cdxgen 과 같은 모양: type, value, slice)
    (facts) releaseTime                          lastModified. CycloneDX 에 자리가 없어 메모리 부가 기록(facts.py)으로만 두고 SPDX 변환기가 적는다
    aibom-internal:model:parameterCount         safetensors.total, 없으면 gguf.total (규제 필드 원본. form 이 옮기고 지운다)
    aibom-internal:model:maxSize                gguf.context_length (규제 필드 원본. form 이 옮기고 지운다)
"""
from __future__ import annotations

import json
import struct
from pathlib import Path, PurePosixPath
from typing import Iterable

from ..domain.facts import Facts
from ..utils.counts import plural
from ..utils.log import detail
from .common import hub
from .common.component import HF_ID, INTERNAL_MODEL_PREFIX, MODEL_TYPE, hub_model_id
from .common.files import find_file, is_inside, relative_path
from .common.licenses import card_licenses
from .common.stage import stage


# ── 로컬 모델: 스캔 대상 안의 모델 파일 ────────────────────────────────────────────────

CONFIG_NAME = "config.json"            # HuggingFace 형식의 모델 설정 파일 이름
GGUF_SUFFIX = ".gguf"                  # GGUF 모델 파일의 확장자
SAFETENSORS_SUFFIX = ".safetensors"    # safetensors 가중치 파일의 확장자

# (llama.cpp 이름, config.json 키 후보). 후보 순서는 llama.cpp convert_hf_to_gguf.py 의 find_hparam 과 같다.
# 앞의 후보부터 보되, 값이 정수인 첫 후보를 쓴다 (null 로 비워 둔 키를 건너뛴다).
HPARAM_BY_CONFIG_KEY: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("block_count", ("n_layers", "num_hidden_layers", "n_layer", "num_layers")),
    ("context_length", ("max_position_embeddings", "n_ctx", "n_positions", "max_length", "max_sequence_length",
                        "model_max_length")),
    ("embedding_length", ("hidden_size", "n_embd", "dim")),
    ("feed_forward_length", ("intermediate_size", "n_inner", "hidden_dim")),
    ("attention_head_count", ("num_attention_heads", "n_head", "n_heads")),
    ("attention_head_count_kv", ("num_key_value_heads", "n_kv_heads")),
    ("rope_dimension_count", ("rotary_dim", "rope_dim")),
    ("vocab_size", ("vocab_size",)),
)
# (llama.cpp 이름, GGUF 헤더 키). 키 앞에는 general.architecture 값이 붙는다 (llama.block_count 처럼).
HPARAM_BY_GGUF_KEY: tuple[tuple[str, str], ...] = (
    ("block_count", "block_count"), ("context_length", "context_length"), ("embedding_length", "embedding_length"),
    ("feed_forward_length", "feed_forward_length"), ("attention_head_count", "attention.head_count"),
    ("attention_head_count_kv", "attention.head_count_kv"), ("rope_dimension_count", "rope.dimension_count"),
    ("vocab_size", "vocab_size"),
)
HPARAM_ORDER: tuple[str, ...] = tuple(name for name, _ in HPARAM_BY_CONFIG_KEY)   # 하이퍼파라미터의 출력 순서

CONFIG_LIMIT = 16 * 1024 ** 2                   # 읽는 config.json 의 최대 크기 (바이트)
SAFETENSORS_HEADER_LIMIT = 100 * 1024 ** 2      # 읽는 safetensors 헤더의 최대 길이 (바이트)
GGUF_MAGIC = b"GGUF"                            # GGUF 파일의 첫 4 바이트
GGUF_VERSIONS = (1, 2, 3)                       # 읽는 GGUF 판
GGUF_HEADER_LIMIT = 64 * 1024 ** 2              # 읽는 GGUF 헤더(메타데이터 + 텐서 정보)의 최대 길이 (바이트)
GGUF_MAX_KV = 100_000                           # GGUF 메타데이터 항목의 최대 수
GGUF_MAX_TENSORS = 1_000_000                    # GGUF 텐서의 최대 수
GGUF_MAX_STRING = 16 * 1024 ** 2                # GGUF 문자열의 최대 길이 (바이트)
GGUF_MAX_DIMS = 8                               # GGUF 텐서의 최대 차원 수
# GGUF 값 종류 → struct 형식. 8=문자열, 9=배열은 따로 읽는다.
GGUF_FIXED: dict[int, str] = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?",
                              10: "<Q", 11: "<q", 12: "<d"}
GGUF_STRING, GGUF_ARRAY = 8, 9                  # GGUF 값 종류 가운데 문자열과 배열

_READ_ERRORS = (OSError, ValueError, UnicodeDecodeError, struct.error, RecursionError)   # 모델 파일을 읽지 못했을 때의 예외


# ── 진입점 ──────────────────────────────────────────────────────────────────

def enrich_local_models(doc: dict, scan_dir: str | None) -> dict:
    """모델 컴포넌트마다 모델 파일에서 읽은 규제 필드 값을 붙인 문서를 돌려준다. 읽을 것이 없으면 문서는 그대로다.
        scan_dir   모델 파일을 읽을 디렉터리 (None 이면 읽을 것이 없다)"""
    if scan_dir is None or not Path(scan_dir).is_dir():
        return doc
    root = Path(scan_dir)
    try:
        root_resolved = root.resolve()
    except OSError:
        return doc
    for comp in _walk(doc.get("components") or []):
        if comp.get("type") == MODEL_TYPE:
            _apply(comp, root, root_resolved)
    return doc


def _walk(components: Iterable[dict]):
    """컴포넌트와 그 아래에 든 컴포넌트를 차례로 낸다."""
    for c in components:
        yield c
        yield from _walk(c.get("components") or [])


def _apply(comp: dict, root: Path, root_resolved: Path) -> None:
    """모델 컴포넌트 하나의 모델 파일을 읽어 하이퍼파라미터와 파라미터 수를 aibom-internal:model:* 프로퍼티로 붙인다."""
    label = comp.get("bom-ref") or comp.get("name") or "?"
    hparams: dict[str, str] = {}
    parameter_count: int | None = None
    for path in _model_files(comp, root, root_resolved):
        rel = relative_path(path, root_resolved)
        if path.name == CONFIG_NAME:
            found = _read(_parse_config, path, rel)
            if found is None:
                continue
            _take(hparams, found, rel, label)
            if parameter_count is None:
                parameter_count = _safetensors_total(path.parent, root_resolved)
        else:
            got = _read(_parse_gguf, path, rel)
            if got is None:
                continue
            found, count = got
            _take(hparams, found, rel, label)
            if parameter_count is None:
                parameter_count = count

    props = _internal_properties(hparams, parameter_count)
    if props:
        comp["properties"] = (comp.get("properties") or []) + props


def _read(parse, path: Path, rel: str):
    """parse 로 파일을 읽은 결과를 돌려준다. 읽지 못하면 -v 줄을 찍고 None 을 돌려준다."""
    try:
        return parse(path)
    except _READ_ERRORS as e:
        detail(f"[model] {rel}: skipped, cannot read ({e.__class__.__name__}: {e})")
        return None


def _take(hparams: dict[str, str], found: dict[str, str], rel: str, label: str) -> None:
    """found 의 값을 hparams 에 더한다. 이미 있는 이름은 먼저 읽은 값을 두고, 값이 다르면 -v 줄을 찍는다."""
    for name, value in found.items():
        if name not in hparams:
            hparams[name] = value
        elif hparams[name] != value:
            detail(f"[model] {label}: hyperparameters[{name}] already has {hparams[name]!r}, {value!r} from {rel} dropped")


# ── 읽을 파일 찾기 ───────────────────────────────────────────────────────────

def _model_files(comp: dict, root: Path, root_resolved: Path) -> list[Path]:
    """컴포넌트의 evidence.occurrences 에 적힌 config.json 과 *.gguf 의 경로를 정렬해 돌려준다. 대상 밖을 가리키는 것은 뺀다."""
    found: set[Path] = set()
    for occurrence in ((comp.get("evidence") or {}).get("occurrences") or []):
        location = occurrence.get("location") if isinstance(occurrence, dict) else None
        if not isinstance(location, str) or not location:
            continue
        name = PurePosixPath(location.replace("\\", "/")).name
        if name != CONFIG_NAME and not name.lower().endswith(GGUF_SUFFIX):
            continue
        path = find_file(root, root_resolved, location)
        if path is not None:
            found.add(path)
    return sorted(found, key=str)


# ── config.json ─────────────────────────────────────────────────────────────

def _parse_config(path: Path) -> dict[str, str]:
    """config.json 의 하이퍼파라미터를 llama.cpp 이름으로 돌려준다. 정수 값만 가져온다."""
    if path.stat().st_size > CONFIG_LIMIT:
        raise ValueError("config.json 이 너무 크다")
    with path.open(encoding="utf-8", errors="replace") as fh:
        config = json.load(fh)
    if not isinstance(config, dict):
        return {}
    text_config = config.get("text_config")
    if isinstance(text_config, dict):                  # 멀티모달은 텍스트 쪽 값이 이긴다 (llama.cpp 와 같다)
        config = {**config, **text_config}
    out: dict[str, str] = {}
    for name, keys in HPARAM_BY_CONFIG_KEY:
        for key in keys:
            if _is_int(config.get(key)):
                out[name] = str(int(config[key]))
                break
    return out


# ── safetensors ─────────────────────────────────────────────────────────────

def _safetensors_total(directory: Path, root_resolved: Path) -> int | None:
    """디렉터리의 *.safetensors 파라미터 수의 합을 돌려준다. 인덱스가 있으면 거기 적힌 샤드만 센다. 하나라도 읽지 못하면 None 이다."""
    try:
        files = sorted((p for p in directory.glob(f"*{SAFETENSORS_SUFFIX}")
                        if p.is_file() and is_inside(p, root_resolved)), key=str)
    except OSError:
        return None
    if not files:
        return None
    total = 0
    for path in _shards(directory, files):
        n = _read(_safetensors_parameters, path, relative_path(path, root_resolved))
        if n is None:
            return None
        total += n
    return total or None


def _shards(directory: Path, files: list[Path]) -> list[Path]:
    """*.safetensors.index.json 의 weight_map 에 적힌 파일만 돌려준다. 인덱스가 없거나 읽지 못하면 전부다."""
    for index in sorted(directory.glob(f"*{SAFETENSORS_SUFFIX}.index.json")):
        try:
            with index.open(encoding="utf-8") as fh:
                weight_map = json.load(fh).get("weight_map")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(weight_map, dict):
            names = {v for v in weight_map.values() if isinstance(v, str)}
            chosen = [p for p in files if p.name in names]
            if chosen:
                return chosen
    return files


def _safetensors_parameters(path: Path) -> int:
    """safetensors 헤더(앞 8 바이트의 길이 + JSON)에 적힌 텐서 shape 의 곱을 모두 더해 돌려준다."""
    with path.open("rb") as fh:
        head = fh.read(8)
        if len(head) < 8:
            raise ValueError("safetensors 헤더가 잘렸다")
        length = struct.unpack("<Q", head)[0]
        if not 0 < length <= SAFETENSORS_HEADER_LIMIT:
            raise ValueError(f"safetensors 헤더 길이가 이상하다: {length}")
        raw = fh.read(length)
    if len(raw) != length:
        raise ValueError("safetensors 헤더가 잘렸다")
    header = json.loads(raw.decode("utf-8", "replace"))
    if not isinstance(header, dict):
        raise ValueError("safetensors 헤더가 객체가 아니다")
    total = 0
    for name, entry in header.items():
        if name == "__metadata__" or not isinstance(entry, dict):
            continue
        shape = entry.get("shape")
        if not isinstance(shape, list) or not all(_is_int(d) and d >= 0 for d in shape):
            continue
        count = 1
        for d in shape:
            count *= int(d)
        total += count
    return total


# ── gguf ────────────────────────────────────────────────────────────────────

def _parse_gguf(path: Path) -> tuple[dict[str, str], int | None]:
    """GGUF 헤더의 메타데이터와 텐서 정보에서 읽은 (하이퍼파라미터, 파라미터 수)를 돌려준다."""
    with path.open("rb") as fh:
        head = fh.read(8)
        if len(head) < 8 or head[:4] != GGUF_MAGIC:
            raise ValueError("GGUF 파일이 아니다")
        version = struct.unpack("<I", head[4:8])[0]
        if version not in GGUF_VERSIONS:
            raise ValueError(f"모르는 GGUF 판 {version}")
        reader = _Gguf(fh, version)
        tensor_count, kv_count = reader.count(), reader.count()
        if kv_count > GGUF_MAX_KV or tensor_count > GGUF_MAX_TENSORS:
            raise ValueError("gguf 헤더가 너무 크다")
        values: dict[str, object] = {}
        lengths: dict[str, int] = {}                   # 배열은 개수만 남긴다 (토큰 목록을 메모리에 올리지 않는다)
        for _ in range(kv_count):
            key = reader.string()
            value = reader.value(reader.number("<I"))
            if isinstance(value, _ArrayLength):
                lengths[key] = int(value)
            else:
                values[key] = value

        hparams: dict[str, str] = {}
        architecture = values.get("general.architecture")
        if isinstance(architecture, str) and architecture:
            for name, suffix in HPARAM_BY_GGUF_KEY:
                value = values.get(f"{architecture}.{suffix}")
                if _is_int(value):
                    hparams[name] = str(int(value))
        if "vocab_size" not in hparams and lengths.get("tokenizer.ggml.tokens"):
            hparams["vocab_size"] = str(lengths["tokenizer.ggml.tokens"])

        total = 0
        for _ in range(tensor_count):
            reader.string()                            # 텐서 이름
            dims = reader.number("<I")
            if dims > GGUF_MAX_DIMS:
                raise ValueError(f"텐서 차원이 {dims}개다")
            count = 1
            for _ in range(dims):
                count *= reader.count()
            reader.number("<I")                        # 텐서 종류
            reader.number("<Q")                        # 데이터 오프셋
            total += count
    return hparams, total or None


class _ArrayLength(int):
    """GGUF 배열 값의 원소 수. 배열의 내용은 담지 않는다."""


class _Gguf:
    """GGUF 헤더를 읽는다. 읽은 바이트를 세어 GGUF_HEADER_LIMIT 을 넘으면 ValueError 다. 길이 필드는 판 1 이 32 비트, 2·3 이 64 비트다."""

    def __init__(self, fh, version: int) -> None:
        """fh 는 헤더 8 바이트를 읽은 다음의 파일, version 은 GGUF 판이다."""
        self.fh = fh
        self.read = 0
        self.length_format = "<I" if version == 1 else "<Q"

    def take(self, n: int) -> bytes:
        """n 바이트를 읽어 돌려준다. 상한을 넘거나 파일이 모자라면 ValueError 다."""
        if n < 0 or self.read + n > GGUF_HEADER_LIMIT:
            raise ValueError("gguf 헤더가 너무 길다")
        data = self.fh.read(n)
        if len(data) != n:
            raise ValueError("gguf 헤더가 잘렸다")
        self.read += n
        return data

    def number(self, fmt: str):
        """struct 형식 fmt 의 값 하나를 읽어 돌려준다."""
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))[0]

    def count(self) -> int:
        """길이 필드 하나를 읽어 돌려준다."""
        return self.number(self.length_format)

    def string(self) -> str:
        """문자열(길이 + UTF-8 바이트) 하나를 읽어 돌려준다."""
        n = self.count()
        if n > GGUF_MAX_STRING:
            raise ValueError("gguf 문자열이 너무 길다")
        return self.take(n).decode("utf-8", "replace")

    def value(self, kind: int):
        """값 종류가 kind 인 값 하나를 읽어 돌려준다. 배열은 건너뛰고 원소 수(_ArrayLength)만 돌려준다."""
        fmt = GGUF_FIXED.get(kind)
        if fmt is not None:
            return self.number(fmt)
        if kind == GGUF_STRING:
            return self.string()
        if kind == GGUF_ARRAY:
            element, n = self.number("<I"), self.count()
            element_format = GGUF_FIXED.get(element)
            if element_format is not None:
                self.take(struct.calcsize(element_format) * n)     # 고정 길이는 통째로 건너뛴다
            else:
                for _ in range(n):
                    self.value(element)
            return _ArrayLength(n)
        raise ValueError(f"모르는 gguf 값 종류 {kind}")


# ── 내부 프로퍼티 ────────────────────────────────────────────────────────────

def _internal_properties(hparams: dict[str, str], parameter_count: int | None) -> list[dict]:
    """하이퍼파라미터와 파라미터 수를 aibom-internal:model:* 프로퍼티로 돌려준다. 키 모양은 정의서의 aibom:model:* 와 같다 (접두어만 다르다)."""
    props: list[dict] = []
    for i, name in enumerate(n for n in HPARAM_ORDER if n in hparams):
        props += [{"name": f"{INTERNAL_MODEL_PREFIX}hyperparameters:{i}:name", "value": name},
                  {"name": f"{INTERNAL_MODEL_PREFIX}hyperparameters:{i}:value", "value": hparams[name]}]
    if parameter_count is not None:
        props.append({"name": INTERNAL_MODEL_PREFIX + "parameterCount", "value": str(parameter_count)})
    return props


def _is_int(value) -> bool:
    """정수인가 (bool 은 아니다)."""
    return isinstance(value, int) and not isinstance(value, bool)


# ── 허브 모델: Hub API ─────────────────────────────────────────────────────────

# task → (입력 형식, 출력 형식). cdxgen lib/parsers/huggingfaceManifest.js 의 HUGGING_FACE_TASK_IO_FORMATS 와 같다
TASK_IO_FORMATS = {
    "automatic-speech-recognition": ("audio", "text"), "conversational": ("text", "text"),
    "feature-extraction": ("text", "vector"), "fill-mask": ("text", "text"), "image-classification": ("image", "text"),
    "image-segmentation": ("image", "image"), "image-text-to-text": ("image", "text"), "image-to-image": ("image", "image"),
    "image-to-text": ("image", "text"), "question-answering": ("text", "text"), "summarization": ("text", "text"),
    "translation": ("text", "text"), "text-generation": ("text", "text"), "text-to-audio": ("text", "audio"),
    "text-to-image": ("text", "image"), "text2text-generation": ("text", "text"), "token-classification": ("text", "text"),
}


HUB_STAGE = "Enriching M-BOM (Hub API)"                    # 단계 줄에 적는 단계 이름


def enrich_hub_models(doc: dict, model_infos: dict | None = None, facts: Facts | None = None) -> tuple[dict, dict, bool | None]:
    """허브 모델을 Hub API 응답으로 채우고 단계 줄을 찍은 뒤 (문서, 쓴 응답, 허브에 닿는지 본 결과)를 돌려준다.
        단계 줄                    "3 hub models" · "2 of 3 hub models (1 without hub info)" · "skipped: huggingface.co unreachable"
        model_infos                허브 모델 id → Hub API 응답 (실패면 None). 주지 않으면 허브에 닿는지 보고(hub.hf_reachable) 모델마다 받는다(hub.fetch_model_info)
        facts                      주면 응답의 lastModified 를 그 모델의 releaseTime 으로 적는다
        쓴 응답                    허브 모델 id → Hub API 응답 (쓰지 못했으면 빈 dict)
        허브에 닿는지 본 결과      True, False (보지 않았으면 None)"""
    targets = {hf: c for c in doc.get("components", []) if (hf := hub_model_id(c))}
    if not targets:
        detail("[enrich] no hub model components, nothing to enrich")
        stage(HUB_STAGE, "skipped: no Hugging Face models")
        return doc, {}, None

    reachable: bool | None = None                            # 허브에 닿는지 본 결과. 보지 않았으면 None
    if model_infos is None:
        reachable = hub.hf_reachable()
        if reachable:
            model_infos = {}
            for hf_id in targets:
                model_infos[hf_id] = hub.fetch_model_info(hf_id)
    if model_infos is None:
        stage(HUB_STAGE, "skipped: huggingface.co unreachable")
        return doc, {}, reachable

    filled = 0                                               # Hub API 로 채운 수
    missing: list[str] = []                                  # 응답이 없던 id
    for hf_id, comp in targets.items():
        info = model_infos.get(hf_id)
        if isinstance(info, dict):
            _apply_model_info(comp, hf_id, info)
            if facts is not None and comp.get("bom-ref"):
                facts.set_time(comp["bom-ref"], "releaseTime", info.get("lastModified"))
            filled += 1
        else:
            missing.append(hf_id)
            detail(f"[enrich] {hf_id}: no Hub API model info, fields left as cdxgen wrote them")
    if missing:
        stage(HUB_STAGE, f"{filled} of {plural(len(targets), 'hub model')} ({len(missing)} without hub info)")
    else:
        stage(HUB_STAGE, plural(filled, "hub model"))
    return doc, model_infos, reachable



# ── Hub API 응답 → 필드 ────────────────────────────────────────────────────────

def _apply_model_info(comp: dict, hf_id: str, info: dict) -> None:
    """Hub API 응답으로 컴포넌트의 비어 있는 필드만 채운다 (머리 설명의 허브 모델 표)."""
    cid = info.get("id") if isinstance(info.get("id"), str) and HF_ID.match(info["id"].strip("/")) else hf_id
    hf_id = cid.strip("/")
    card = info.get("cardData") if isinstance(info.get("cardData"), dict) else {}
    if not comp.get("version") and isinstance(info.get("sha"), str) and info["sha"]:
        comp["version"] = info["sha"]
    if not comp.get("licenses") and (licenses := card_licenses(card)):
        comp["licenses"] = licenses
    if not comp.get("description"):
        text = next((t for t in (card.get("model_description"), card.get("description")) if isinstance(t, str) and t.strip()), None)
        if text:
            comp["description"] = " ".join(text.split())
    if not comp.get("supplier") and isinstance(info.get("author"), str) and info["author"]:
        comp["supplier"] = {"name": info["author"]}
    refs = [{"type": "distribution", "url": f"https://huggingface.co/{hf_id}"}]
    refs += [{"type": "documentation", "url": f"https://arxiv.org/abs/{t[len('arxiv:'):]}"}
             for t in _as_list(info.get("tags")) if isinstance(t, str) and t.startswith("arxiv:") and t[len("arxiv:"):]]
    existing = {(r.get("type"), r.get("url")) for r in comp.get("externalReferences") or []}
    new_refs = [r for r in refs if (r["type"], r["url"]) not in existing]
    if new_refs:
        comp["externalReferences"] = (comp.get("externalReferences") or []) + new_refs
    _pedigree(comp, card)
    _model_card(comp, info, card)
    _regulation_facts(comp, info)


def _pedigree(comp: dict, card: dict) -> None:
    """pedigree.ancestors 가 비어 있으면 cardData.base_model 로 채우고, base_model_relation 을 notes 앞에 적는다."""
    pedigree = comp.get("pedigree") or {}
    if pedigree.get("ancestors"):
        return
    ancestors = []
    for base in _as_list(card.get("base_model")):
        base = base.strip() if isinstance(base, str) else ""
        if base and HF_ID.match(base):
            group, _, name = base.rpartition("/")
            ancestors.append({"type": "machine-learning-model", **({"group": group} if group else {}), "name": name,
                              "purl": f"pkg:huggingface/{base}"})
    if not ancestors:
        return
    pedigree["ancestors"] = ancestors
    relation = card.get("base_model_relation")
    notes = pedigree.get("notes") if isinstance(pedigree.get("notes"), str) else ""
    if isinstance(relation, str) and relation.strip() and "Hugging Face relation:" not in notes:
        pedigree["notes"] = "; ".join(n for n in (f"Hugging Face relation: {relation.strip()}", notes) if n)   # cdxgen 의 로컬 카드와 같은 모양
    comp["pedigree"] = pedigree


def _model_card(comp: dict, info: dict, card: dict) -> None:
    """modelCard 의 modelParameters(task, 아키텍처, 입출력 형식)와 performanceMetrics 가운데 비어 있는 것을 채운다."""
    config = info.get("config") if isinstance(info.get("config"), dict) else {}
    gguf = info.get("gguf") if isinstance(info.get("gguf"), dict) else {}
    task = next((t for t in (info.get("pipeline_tag"), card.get("pipeline_tag"), _model_index_task(card)) if isinstance(t, str) and t), None)
    architectures = config.get("architectures") if isinstance(config.get("architectures"), list) else []
    values = {
        "task": task,
        "architectureFamily": next((v for v in (config.get("model_type"), gguf.get("architecture")) if isinstance(v, str) and v), None),
        "modelArchitecture": architectures[0] if architectures and isinstance(architectures[0], str) else None,
    }
    io = TASK_IO_FORMATS.get(task.lower()) if task else None
    io = io or _widget_io(card.get("widget") or info.get("widgetData"))
    have = (comp.get("modelCard") or {}).get("modelParameters") or {}
    updates = {key: value for key, value in values.items() if value and not have.get(key)}
    if io and not have.get("inputs") and not have.get("outputs"):
        updates["inputs"], updates["outputs"] = [{"format": io[0]}], [{"format": io[1]}]
    if updates:
        comp.setdefault("modelCard", {}).setdefault("modelParameters", {}).update(updates)
    metrics = _performance_metrics(card.get("model-index") or info.get("model-index"))
    if metrics and not ((comp.get("modelCard") or {}).get("quantitativeAnalysis") or {}).get("performanceMetrics"):
        comp.setdefault("modelCard", {}).setdefault("quantitativeAnalysis", {})["performanceMetrics"] = metrics


def _model_index_task(card: dict) -> str | None:
    """model-index 의 결과에 적힌 첫 task 를 돌려준다. 없으면 None 이다."""
    for entry in _as_list(card.get("model-index")):
        for result in _as_list(entry.get("results")) if isinstance(entry, dict) else []:
            task = (result.get("task") or {}).get("type") if isinstance(result, dict) and isinstance(result.get("task"), dict) else None
            if isinstance(task, str) and task:
                return task
    return None


def _widget_io(widgets) -> tuple[str, str] | None:
    """widget 예시에서 짐작한 (입력 형식, 출력 형식)을 돌려준다. 없으면 None 이다. cdxgen inferModelIoParameters 와 같은 규칙이다.
        글 (text, messages, sentences)   ("text", "text")
        그림 (src)                       ("image", "text") 또는 ("image", "image")
        표 (table, structured_data)      ("structured-data", "text")"""
    for widget in _as_list(widgets):
        if not isinstance(widget, dict):
            continue
        if widget.get("messages") or widget.get("text") or widget.get("sentences"):
            return ("text", "text")
        if widget.get("src"):
            return ("image", "text" if (widget.get("output") or {}).get("text") else "image")
        if widget.get("table") or widget.get("structured_data"):
            return ("structured-data", "text")
    return None


def _performance_metrics(model_index) -> list[dict]:
    """model-index 의 metric 마다 {type, value(문자열), slice "데이터셋 이름 / split"} 을 돌려준다. 값이 없는 metric 은 뺀다.
    cdxgen createPerformanceMetrics 와 같은 규칙이다."""
    out = []
    for entry in _as_list(model_index):
        for result in _as_list(entry.get("results")) if isinstance(entry, dict) else []:
            if not isinstance(result, dict):
                continue
            dataset = result.get("dataset") if isinstance(result.get("dataset"), dict) else {}
            slice_ = " / ".join(str(x) for x in (dataset.get("name"), dataset.get("split")) if x)
            for metric in _as_list(result.get("metrics")):
                if not isinstance(metric, dict) or not (metric.get("type") or metric.get("name")):
                    continue
                value = metric.get("value")
                if value is None or str(value) == "":
                    continue
                out.append({"type": str(metric.get("type") or metric.get("name")), "value": str(value), **({"slice": slice_} if slice_ else {})})
    return out


def _regulation_facts(comp: dict, info: dict) -> None:
    """응답의 파라미터 수와 컨텍스트 길이를 aibom-internal:model:* 프로퍼티(parameterCount, maxSize)로 붙인다."""
    safetensors = info.get("safetensors") if isinstance(info.get("safetensors"), dict) else {}
    gguf = info.get("gguf") if isinstance(info.get("gguf"), dict) else {}
    props = []
    count = next((v for v in (safetensors.get("total"), gguf.get("total")) if isinstance(v, int) and not isinstance(v, bool) and v >= 0), None)
    if count is not None:
        props.append({"name": INTERNAL_MODEL_PREFIX + "parameterCount", "value": str(count)})
    context = gguf.get("context_length")
    if isinstance(context, int) and not isinstance(context, bool) and context > 0:
        props.append({"name": INTERNAL_MODEL_PREFIX + "maxSize", "value": str(context)})
    have = comp.get("properties") or []
    props = [p for p in props if p not in have]
    if props:
        comp["properties"] = have + props


def _as_list(value) -> list:
    """값을 리스트로 돌려준다 (None 은 빈 리스트, 리스트가 아닌 값은 하나짜리 리스트)."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
