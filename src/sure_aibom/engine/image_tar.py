"""이미지 tar 를 디렉터리로 푼다.

    unpack_image   이미지 풀기

tar 의 안쪽 모양은 둘이다.
    docker save, crane   manifest.json (Config, Layers)
    OCI 레이아웃          index.json, blobs/

레이어는 순서대로 겹쳐 쓴다. 화이트아웃(.wh.<이름>, .wh..wh..opq)은 아래 레이어의 것을 지운다.
항목마다 tarfile 의 data 필터를 거쳐 경로 탈출과 장치 파일을 막고, 이미지 안의 절대 경로를 가리키는 심볼릭 링크는 푼 디렉터리 안을 가리키게 고친다.
"""
from __future__ import annotations

import json
import os
import shutil
import tarfile
from pathlib import Path

from ..utils.counts import plural
from ..utils.exceptions import ImageExtractionError
from ..utils.host import host_arch
from .common.stage import stage, stage_failed

WHITEOUT = ".wh."                # 화이트아웃 항목 이름의 앞머리. 아래 레이어의 같은 이름을 지우라는 표시다 (.wh.<이름>)
OPAQUE = ".wh..wh..opq"          # 그 디렉터리에 있는 아래 레이어의 것을 모두 지우라는 표시
# 매니페스트가 아니라 인덱스(플랫폼별 매니페스트의 목록)임을 알리는 mediaType
INDEX_MEDIA_TYPES = {"application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json"}
NAME_ANNOTATIONS = ("org.opencontainers.image.ref.name", "io.containerd.image.name")   # 이미지 이름을 담은 annotation 키
ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"   # zstd 로 압축한 파일의 첫 4 바이트


# ── .tar → 디렉터리 ───────────────────────────────────────────────────────────

def unpack_image(source: str | None, workdir: Path, failed: list[str]) -> tuple[str | None, str | None]:
    """이미지 tar 를 workdir/rootfs 에 풀고 단계 줄을 찍는다. (파일을 읽을 디렉터리, tar 에 적힌 이미지 이름) 을 돌려주고, source 에 따라 다르다.
        이미지 tar   (푼 폴더, tar 에 적힌 이미지 이름). 풀지 못하면 실패한 단계 줄을 찍고, failed 에 "unpacking image" 를 적고, (None, None) 을 돌려준다
        디렉터리     (그 디렉터리, None) (풀 것이 없다)
        None         (None, None) (이미지를 받지 못했다)"""
    if source is None:
        return None, None
    if Path(source).is_dir():
        return source, None
    rootfs = workdir / "rootfs"
    try:
        layers, name = _extract_layers(Path(source), rootfs)
    except ImageExtractionError as e:
        stage_failed("Unpacking image", e)
        failed.append("unpacking image")
        return None, None
    stage("Unpacking image", plural(layers, "layer"))
    return str(rootfs), name


def _extract_layers(tar_path: Path, rootfs: Path) -> tuple[int, str | None]:
    """이미지 tar 의 레이어를 rootfs 에 순서대로 풀고 (레이어 수, tar 에 적힌 이미지 이름) 을 돌려준다. 적힌 이름이 없으면 None 이다.
    풀지 못하면 ImageExtractionError 다."""
    rootfs.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(tar_path) as outer:
            members = {m.name.removeprefix("./"): m for m in outer.getmembers()}
            layers, name = _layers_of(outer, members)
            for layer_name in layers:
                if layer_name not in members:
                    raise ImageExtractionError(f"layer {layer_name} is missing")
                with outer.extractfile(members[layer_name]) as raw:
                    if raw.read(4) == ZSTD_MAGIC:
                        raise ImageExtractionError("zstd-compressed layers are not supported")
                    raw.seek(0)
                    with tarfile.open(fileobj=raw, mode="r:*") as layer:
                        _apply_layer(layer, rootfs)
    except (tarfile.TarError, OSError, ValueError, KeyError, TypeError) as e:
        raise ImageExtractionError(f"cannot unpack {tar_path.name}: {e}") from e
    return len(layers), name


def _layers_of(outer: tarfile.TarFile, members: dict[str, tarfile.TarInfo]) -> tuple[list[str], str | None]:
    """(레이어 항목 이름들, 이미지 이름) 을 돌려준다. manifest.json 이 있으면 거기서, 없으면 index.json 에서 읽는다."""
    if "manifest.json" in members:
        entries = _json(outer, members, "manifest.json")
        if not isinstance(entries, list) or not entries:
            raise ImageExtractionError("manifest.json lists no image")
        entry = _for_this_machine(entries, lambda e: _platform_of(_json(outer, members, e.get("Config", ""))))
        tags = entry.get("RepoTags") or []
        return [layer.removeprefix("./") for layer in entry.get("Layers") or []], (tags[0] if tags else None)
    if "index.json" in members:
        manifest, name = _resolve_index(outer, members, _json(outer, members, "index.json"), None)
        return [_blob(layer["digest"]) for layer in manifest.get("layers") or []], name
    raise ImageExtractionError("not an image tar (no manifest.json or index.json)")


def _resolve_index(outer, members, index: dict, name: str | None) -> tuple[dict, str | None]:
    """OCI 인덱스에서 (이미지 매니페스트, 이미지 이름) 을 찾아 돌려준다. 플랫폼이 여럿이면 이 머신의 것을 고르고, 인덱스가 인덱스를 가리키면 따라 들어간다."""
    descriptors = index.get("manifests") or []
    if not descriptors:
        raise ImageExtractionError("index.json lists no image")
    chosen = _for_this_machine(descriptors, lambda d: _platform_of(d.get("platform") or {}))
    name = name or _name_of(chosen) or next((n for n in map(_name_of, descriptors) if n), None)
    manifest = _json(outer, members, _blob(chosen["digest"]))
    if chosen.get("mediaType") in INDEX_MEDIA_TYPES or "manifests" in manifest:
        return _resolve_index(outer, members, manifest, name)
    return manifest, name


def _name_of(descriptor: dict) -> str | None:
    """인덱스 항목에 적힌 이미지 이름 (NAME_ANNOTATIONS). 없으면 None 이다."""
    annotations = descriptor.get("annotations") or {}
    return next((annotations[k] for k in NAME_ANNOTATIONS if annotations.get(k)), None)


def _for_this_machine(candidates: list[dict], platform_of) -> dict:
    """후보 가운데 이 머신의 (os, CPU 종류) 와 맞는 것을 돌려준다. 없으면 첫 번째다."""
    wanted = ("linux", host_arch())
    for candidate in candidates:
        try:
            if platform_of(candidate) == wanted:
                return candidate
        except ImageExtractionError:
            continue
    return candidates[0]


def _platform_of(obj: dict) -> tuple[str, str]:
    """(os, CPU 종류) (예: ("linux", "amd64"))."""
    return (str(obj.get("os", "")), str(obj.get("architecture", "")))


def _blob(digest: str) -> str:
    """다이제스트가 가리키는 tar 안의 항목 이름 (sha256:ab12… → blobs/sha256/ab12…)."""
    algorithm, _, hex_digest = digest.partition(":")
    return f"blobs/{algorithm}/{hex_digest}"


def _json(outer: tarfile.TarFile, members: dict[str, tarfile.TarInfo], name: str):
    """tar 안의 JSON 항목을 읽어 돌려준다. 항목이 없거나 JSON 이 아니면 ImageExtractionError 다."""
    if name not in members:
        raise ImageExtractionError(f"{name} is missing")
    with outer.extractfile(members[name]) as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as e:
            raise ImageExtractionError(f"{name} is not JSON") from e


def _apply_layer(layer: tarfile.TarFile, rootfs: Path) -> None:
    """레이어 하나를 rootfs 위에 겹쳐 쓴다. 화이트아웃을 먼저 처리하고 (아래 레이어의 것만 지운다) 이 레이어의 항목을 푼다."""
    members = layer.getmembers()
    for m in members:
        directory, base = os.path.split(m.name)
        if base == OPAQUE:
            _remove_children(_safe_join(rootfs, directory))
        elif base.startswith(WHITEOUT):
            _remove(_safe_join(rootfs, os.path.join(directory, base[len(WHITEOUT):])))
    link_filter = _filter_for(rootfs)
    for m in members:
        if os.path.basename(m.name).startswith(WHITEOUT):
            continue
        target = _safe_join(rootfs, m.name)
        if target is None:
            continue
        _clear(target, m)
        try:
            layer.extract(m, path=rootfs, filter=link_filter)
        except (tarfile.FilterError, tarfile.ExtractError, OSError):
            continue            # 장치 파일, 밖을 가리키는 링크, 권한 문제는 건너뛴다


def _filter_for(rootfs: Path):
    """레이어 항목을 풀 때 쓸 필터. 절대 경로 심볼릭 링크를 rootfs 안을 가리키게 고친 다음 tarfile 의 data 필터에 넘긴다."""
    root = str(rootfs)

    def _filter(member: tarfile.TarInfo, dest: str) -> tarfile.TarInfo | None:
        """항목 하나를 고쳐 돌려준다. 풀면 안 되는 항목이면 tarfile 이 오류를 낸다."""
        if member.issym() and member.linkname.startswith("/"):       # 이미지 안의 절대 경로 → rootfs 안의 상대 경로
            here = os.path.dirname(os.path.join(root, member.name.lstrip("/")))
            member = member.replace(linkname=os.path.relpath(os.path.join(root, member.linkname.lstrip("/")), here))
        return tarfile.data_filter(member, dest)

    return _filter


def _safe_join(rootfs: Path, name: str) -> str | None:
    """rootfs 안의 경로. rootfs 밖으로 나가는 이름이면 None 이다."""
    root = str(rootfs)
    path = os.path.normpath(os.path.join(root, name.lstrip("/")))
    return path if path == root or path.startswith(root + os.sep) else None


def _clear(target: str, member: tarfile.TarInfo) -> None:
    """풀 자리에 종류가 다른 것이 있으면 먼저 지운다 (파일 자리에 디렉터리, 링크 자리에 파일 등)."""
    if not os.path.lexists(target):
        return
    if member.isdir():
        if os.path.islink(target) or not os.path.isdir(target):
            os.unlink(target)
    else:
        _remove(target)


def _remove(path: str | None) -> None:
    """파일, 링크, 디렉터리(안의 것까지)를 지운다. 없으면 아무것도 하지 않는다."""
    if path is None or not os.path.lexists(path):
        return
    if os.path.isdir(path) and not os.path.islink(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        os.unlink(path)


def _remove_children(path: str | None) -> None:
    """디렉터리 안의 것을 모두 지운다. 디렉터리는 남긴다."""
    if path is None or not os.path.isdir(path) or os.path.islink(path):
        return
    for child in os.listdir(path):
        _remove(os.path.join(path, child))
