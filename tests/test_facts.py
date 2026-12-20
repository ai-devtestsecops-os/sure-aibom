"""facts — CycloneDX 문서에 자리가 없어 SPDX 출력에만 나가는 값 (데이터셋 역할, 생성·공개 시각).
컴포넌트의 프로퍼티로 적어 두었다가 Facts 로 옮기고, SPDX 변환기만 읽는다."""
import pytest

from sure_aibom.engine.common.facts import Facts, _normalize_time, move_notes, note_release_time, note_role, repoint_roles

TRAINED, TESTED, RELEASED = ("aibom-internal:spdx:" + name for name in ("trainedOn", "testedOn", "releaseTime"))   # 적어 두는 프로퍼티의 이름


def prop(name: str, value: str) -> dict:
    return {"name": name, "value": value}


@pytest.mark.parametrize("value, expected", [
    ("2024-02-19T11:06:12.000Z", "2024-02-19T11:06:12Z"),                  # 허브 lastModified
    ("2025-09-30T12:34:56.123456789Z", "2025-09-30T12:34:56Z"),            # OCI created (나노초)
    ("2026-10-01T09:00:00+09:00", "2026-10-01T00:00:00Z"),                 # 시간대는 UTC 로
    ("2026-10-01 00:00:00", "2026-10-01T00:00:00Z"),                       # 시간대 표시가 없으면 UTC 로 본다
    ("2026-10-01", None),                                                  # 날짜만 있으면 시각을 지어내지 않는다
    ("yesterday", None), ("", None), (None, None), (1700000000, None),
])
def test_normalize_time_gives_spdx_date_time_stamps_or_nothing(value, expected):
    assert _normalize_time(value) == expected


def test_roles_and_times_are_checked_and_unreadable_times_are_ignored():
    facts = Facts()
    facts.add_role("m", "d", "training")
    facts.add_role("m", "d", "evaluation")
    facts.set_time("d", "releaseTime", "2024-01-04T12:09:45.000Z")
    facts.set_time("m", "builtTime", "2024-01-04")                         # 못 읽는 값은 아무것도 안 적는다
    assert facts.roles == {("m", "d"): {"training", "evaluation"}} and facts.times == {"d": {"releaseTime": "2024-01-04T12:09:45Z"}}
    with pytest.raises(ValueError):
        facts.add_role("m", "d", "validation")
    with pytest.raises(ValueError):
        facts.set_time("m", "validUntilTime", "2030-01-01T00:00:00Z")


def test_notes_are_written_on_the_component_as_properties():
    """적어 두는 값은 컴포넌트의 프로퍼티가 된다. 같은 역할은 한 번만 적히고, 공개한 시각은 나중 값만 남으며, 못 읽는 시각은 적지 않는다."""
    model = {"bom-ref": "m", "properties": [prop("cdx:ai:kind", "model")]}
    note_role(model, "d1", "evaluation")
    note_role(model, "d2", "training")
    note_role(model, "d1", "training")
    note_role(model, "d1", "training")
    note_release_time(model, "2024-02-19T11:06:12.000Z")
    note_release_time(model, "2024-01-04")                                 # 못 읽는 값은 아무것도 안 적는다
    note_release_time(model, "2025-01-01T09:00:00+09:00")
    assert model["properties"] == [prop("cdx:ai:kind", "model"), prop(TESTED, "d1"), prop(TRAINED, "d2"), prop(TRAINED, "d1"),
                                   prop(RELEASED, "2025-01-01T00:00:00Z")]
    bare = {"bom-ref": "d"}
    note_release_time(bare, "yesterday")
    assert "properties" not in bare                                        # 적을 것이 없으면 properties 를 만들지 않는다
    with pytest.raises(ValueError):
        note_role(model, "d1", "validation")


def test_repoint_roles_follows_a_changed_dataset_ref_and_keeps_one_of_each():
    """데이터셋의 bom-ref 가 바뀌면 적어 둔 역할이 따라간다. 돌린 것은 맨 뒤에 다시 적히고, 새 bom-ref 로 같은 역할이 이미 있으면 하나만 남는다."""
    a = {"bom-ref": "a", "properties": [prop(TRAINED, "old"), prop("cdx:ai:kind", "model"), prop(TESTED, "old"), prop(TRAINED, "keep"),
                                        prop(RELEASED, "2024-01-01T00:00:00Z")]}
    b = {"bom-ref": "b", "properties": [prop(TRAINED, "new"), prop(TRAINED, "old")]}
    c = {"bom-ref": "c"}
    repoint_roles([a, b, c], "old", "new")
    repoint_roles([a, b, c], "same", "same")
    assert a["properties"] == [prop("cdx:ai:kind", "model"), prop(TRAINED, "keep"), prop(RELEASED, "2024-01-01T00:00:00Z"),
                               prop(TRAINED, "new"), prop(TESTED, "new")]
    assert b["properties"] == [prop(TRAINED, "new")] and c == {"bom-ref": "c"}


def test_move_notes_moves_the_noted_values_into_facts_and_removes_the_properties():
    """적어 둔 값은 Facts 로 옮겨지고 그 프로퍼티는 컴포넌트에서 없어진다. 다른 프로퍼티와 원래 목록은 그대로이고, 적어 둔 것뿐이던
    properties 는 없어진다. 공개한 시각이 여럿이면 먼저 나온 값이다."""
    props = [prop(TESTED, "d1"), prop("cdx:ai:kind", "model"), prop(TRAINED, "d2"), prop(TRAINED, "d1"),
             prop(RELEASED, "2024-01-01T00:00:00Z"), prop(RELEASED, "2025-01-01T00:00:00Z")]
    model = {"bom-ref": "old-m", "properties": props}
    only = {"bom-ref": "d", "properties": [prop(RELEASED, "2023-01-01T00:00:00Z")]}
    plain = {"bom-ref": "p", "properties": [prop("x", "y")]}
    facts = Facts()
    for comp, ref in ((model, "m"), (only, "d"), (plain, "p"), ({"bom-ref": "q"}, "q")):
        move_notes(comp, ref, facts)
    assert list(facts.roles.items()) == [(("m", "d1"), {"evaluation", "training"}), (("m", "d2"), {"training"})]   # 쌍은 처음 적힌 순서다
    assert facts.times == {"m": {"releaseTime": "2024-01-01T00:00:00Z"}, "d": {"releaseTime": "2023-01-01T00:00:00Z"}}
    assert model["properties"] == [prop("cdx:ai:kind", "model")] and len(props) == 6 and "properties" not in only
    assert plain["properties"] == [prop("x", "y")]


def test_repoint_all_moves_many_refs_at_once_and_keeps_the_order():
    """병합이 bom-ref 를 다시 매길 때 쓴다. 옛 이름과 새 이름이 엇갈려도 한 번에 옮기고, 기록의 순서는 그대로다."""
    facts = Facts()
    facts.add_role("a", "d1", "training")
    facts.add_role("b", "d2", "evaluation")
    facts.add_role("c", "d1", "training")
    facts.set_time("a", "releaseTime", "2024-01-01T00:00:00Z")
    facts.set_time("b", "releaseTime", "2025-01-01T00:00:00Z")
    facts.set_time("b", "builtTime", "2023-01-01T00:00:00Z")
    facts.repoint_all({"a": "b", "b": "c", "d1": "d1"})                    # a → b, b → c. 하나씩 차례로 옮기면 a 의 기록까지 c 로 간다
    assert list(facts.roles.items()) == [(("b", "d1"), {"training"}), (("c", "d2"), {"evaluation"}), (("c", "d1"), {"training"})]
    assert facts.times == {"b": {"releaseTime": "2024-01-01T00:00:00Z"}, "c": {"releaseTime": "2025-01-01T00:00:00Z", "builtTime": "2023-01-01T00:00:00Z"}}
    facts.repoint_all({"b": "c"})                                          # 같은 bom-ref 로 모이면 역할은 합치고 시각은 먼저 적힌 값이 남는다
    assert list(facts.roles.items()) == [(("c", "d1"), {"training"}), (("c", "d2"), {"evaluation"})]
    assert facts.times == {"c": {"releaseTime": "2024-01-01T00:00:00Z", "builtTime": "2023-01-01T00:00:00Z"}}
