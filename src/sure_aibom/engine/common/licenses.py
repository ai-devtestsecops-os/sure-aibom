"""라이선스 값을 CycloneDX licenses[] 항목으로 바꾼다.

    license_entry   라이선스 값 하나 → 항목 하나
    card_licenses   Hugging Face 카드의 license → 항목 목록

값이 SPDX id 면 license.id 에 스키마의 표기로 적고, 아니면 license.name 에 적는다.
Hugging Face 카드는 SPDX 목록에 없는 라이선스를 `license: other` 와 license_name, license_link 로 적는다.
"""
from __future__ import annotations

import json
from importlib.resources import files


def _load_spdx_ids() -> dict[str, str]:
    """SPDX 라이선스 id 표를 읽어 돌려준다. schemas/spdx.schema.json 의 enum 이다."""
    with (files("sure_aibom.engine.common") / "schemas" / "spdx.schema.json").open(encoding="utf-8") as fh:
        return {i.lower(): i for i in json.load(fh).get("enum") or []}


SPDX_IDS = _load_spdx_ids()          # SPDX 라이선스 id 표. 소문자 id → 스키마의 표기 (apache-2.0 → Apache-2.0)


def license_entry(value: str, url: str | None = None) -> dict:
    """라이선스 값 하나를 licenses[] 항목으로 바꿔 돌려준다. url 을 주면 항목에 같이 적는다."""
    canonical = SPDX_IDS.get(value.strip().lower())
    entry: dict = {"id": canonical} if canonical else {"name": value.strip()}
    if url:
        entry["url"] = url
    return {"license": entry}


def card_licenses(card: dict) -> list[dict]:
    """모델과 데이터셋 카드의 license (글 하나나 목록) 를 licenses[] 항목 목록으로 바꿔 돌려준다.
    `other` 는 license_name 이 있으면 그 이름으로 적고, license_link 를 url 로 적는다."""
    values = card.get("license")
    values = values if isinstance(values, list) else [values]
    name, link = card.get("license_name"), card.get("license_link")
    out = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            continue
        if value.strip().lower() == "other":
            out.append(license_entry(name if isinstance(name, str) and name.strip() else value,
                                     link if isinstance(link, str) and link.startswith(("http://", "https://")) else None))
        else:
            out.append(license_entry(value))
    return out
