"""cli — 도움말 한 장과 인자 처리. 도구를 돌리지 않는다."""
import json
import re
from pathlib import Path

import pytest

import sure_aibom.engine.common.hub as hub
import sure_aibom.engine.cdxgen as cdxgen_engine
import sure_aibom.engine.syft as syft_engine
import sure_aibom.service.scan_service as scan_service
import sure_aibom.service.validate_service as validate_service
from sure_aibom import NAME, __version__
from sure_aibom.cli import HELP, build_parser, main
from sure_aibom.engine.common.component import groups

README = Path(__file__).parents[1] / "README.md"


@pytest.mark.parametrize("argv", [["--help"], ["-h"], ["scan", "--help"], ["validate", "-h"], []])
def test_every_help_entry_prints_the_same_page(argv, capsys):
    if argv:
        with pytest.raises(SystemExit) as e:
            main(argv)
        assert e.value.code == 0
    else:
        assert main(argv) == 0                                     # 명령 없이 실행하면 도움말
    assert capsys.readouterr().out == HELP


def test_readme_usage_block_is_the_help_page():
    """README 의 사용 절은 --help 와 글자까지 같다. 한쪽만 고치면 여기서 걸린다."""
    block = re.search(r"## 사용\n\n```\n(.*?)```\n", README.read_text(encoding="utf-8"), re.S)
    assert block and block.group(1) == HELP


def test_help_mentions_every_option_the_parser_accepts():
    parser = build_parser()
    commands = next(a for a in parser._actions if a.dest == "command").choices
    for sub in [parser, *commands.values()]:
        for action in sub._actions:
            for flag in action.option_strings:
                assert flag in HELP, f"{sub.prog} 의 {flag} 가 도움말에 없다"
            if action.metavar and action.metavar != "<command>":
                assert action.metavar in HELP, f"{sub.prog} 의 {action.metavar} 가 도움말에 없다"
    for name in commands:
        assert f"  {name} <" in HELP


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0 and capsys.readouterr().out.strip() == f"{NAME} {__version__}"


@pytest.mark.parametrize("argv, message", [
    (["scan"], "sure-aibom scan: error: the following arguments are required: <target>"),
    (["scan", "x", "--spec", "2.0"], "sure-aibom scan: error: argument --spec: invalid choice: '2.0'"),
    (["scan", "x", "--form", "typed"], "sure-aibom: error: unrecognized arguments: --form typed"),
    (["validate"], "sure-aibom validate: error: the following arguments are required: <bom>"),
])
def test_usage_errors_exit_2_and_name_the_command(argv, message, capsys):
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2 and message in capsys.readouterr().err


def test_a_missing_data_path_is_an_error_before_any_tool_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(syft_engine, "_run_syft", lambda *a: pytest.fail("데이터 경로가 틀렸는데 도구를 돌렸다"))
    out = tmp_path / "bom.json"
    assert main(["scan", str(tmp_path), "-o", str(out), "--data", str(tmp_path / "nope"), "--data", str(tmp_path)]) == 2
    assert f"[sure-aibom] error: data path not found: {tmp_path / 'nope'}" in capsys.readouterr().err
    assert not out.exists()


def test_hub_datasets_in_data_are_not_paths_and_a_malformed_one_stops_the_scan(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(syft_engine, "_run_syft", lambda *a: pytest.fail("--data 가 틀렸는데 도구를 돌렸다"))
    out = tmp_path / "bom.json"
    assert main(["scan", str(tmp_path), "-o", str(out), "--data", "hf://datasets/a/b/train.csv"]) == 2
    assert "[sure-aibom] error: hf://datasets/a/b/train.csv: not a Hugging Face dataset" in capsys.readouterr().err
    assert main(["scan", str(tmp_path), "-o", str(out), "--data", "hf://datasets/stanfordnlp/imdb", "--data", str(tmp_path / "nope")]) == 2
    assert f"[sure-aibom] error: data path not found: {tmp_path / 'nope'}\n" in capsys.readouterr().err   # 허브 데이터셋은 경로로 보지 않는다
    assert not out.exists()


def test_a_revision_the_hub_says_does_not_exist_stops_the_scan_before_any_tool_runs(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(syft_engine, "_run_syft", lambda *a: pytest.fail("리비전이 틀렸는데 도구를 돌렸다"))
    monkeypatch.setattr(hub, "hf_reachable", lambda: True)
    monkeypatch.setattr(hub, "fetch_revision_error", lambda hf_id, revision: (404, f"Invalid rev id: {revision}"))
    out = tmp_path / "bom.json"
    assert main(["scan", str(tmp_path), "-o", str(out), "--data", "hf://datasets/stanfordnlp/imdb@nope-branch"]) == 2
    assert ("[sure-aibom] error: hf://datasets/stanfordnlp/imdb@nope-branch: revision not found on huggingface.co "
            "(Invalid rev id: nope-branch)") in capsys.readouterr().err
    assert not out.exists()


def test_data_can_be_given_more_than_once():
    args = build_parser().parse_args(["scan", "x", "--data", "a", "--data", "b"])
    assert args.data == ["a", "b"] and build_parser().parse_args(["scan", "x"]).data == []


def test_groups_count_only_real_datasets_as_datasets():
    """type=data 라도 data[] 에 dataset 항목이 없으면(cdxgen 의 apt 저장소 설정) 데이터셋으로 세지 않는다."""
    comps = [
        {"type": "library", "name": "numpy"}, {"type": "operating-system", "name": "debian"},
        {"type": "machine-learning-model", "name": "bert"},
        {"type": "data", "name": "imdb", "data": [{"type": "dataset", "name": "stanfordnlp/imdb"}]},
        {"type": "data", "name": "deb.debian.org/debian", "data": []},
        {"type": "file", "name": "/usr/bin/apt"},
    ]
    assert groups({"components": comps}) == "2 packages, 1 model, 1 dataset, 1 file, 1 other"
    assert groups({"components": comps}, skip=("datasets",)) == "2 packages, 1 model, 1 file, 1 other"
    assert groups({"components": []}) == "nothing found" and groups({}) == "nothing found"


@pytest.mark.parametrize("argv, message", [
    (["scan", "./nowhere", "--format", "spdx", "--spec", "1.7"], "1.7 is not a spdx spec (use 3.0.1 or v0.6)"),
    (["scan", "./nowhere", "--spec", "3.0.1"], "3.0.1 is not a cyclonedx spec (use 1.7 or v0.6)"),
])
def test_a_spec_of_the_other_format_is_a_usage_error_before_anything_runs(argv, message, capsys):
    """형식과 spec 이 맞지 않으면 대상을 보기도 전에 2 로 끝낸다 (없는 대상을 줘도 그 오류가 아니라 이 오류다)."""
    assert main(argv) == 2
    assert capsys.readouterr().err.strip() == f"[sure-aibom] error: {message}"


def test_validate_refuses_a_spec_of_the_other_format(tmp_path, capsys):
    spdx = tmp_path / "bom.spdx.json"
    spdx.write_text('{"@context": "https://spdx.org/rdf/3.0.1/spdx-context.jsonld", "@graph": []}', encoding="utf-8")
    assert main(["validate", str(spdx), "--spec", "1.7"]) == 2
    assert "error: 1.7 is not a spdx spec" in capsys.readouterr().err
    neither = tmp_path / "x.json"
    neither.write_text('{"hello": 1}', encoding="utf-8")
    assert main(["validate", str(neither), "--spec", "1.7"]) == 2
    assert "not a CycloneDX or SPDX document" in capsys.readouterr().err


def test_validate_reports_a_file_it_cannot_read(tmp_path, capsys):
    """파일이 없거나, JSON 이 아니거나, UTF-8 이 아니면 그 이유 한 줄만 찍고 2 로 끝낸다 (형식을 모른다는 줄은 찍지 않는다)."""
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    utf16 = tmp_path / "utf16.json"
    utf16.write_text('{"bomFormat": "CycloneDX"}', encoding="utf-16")
    for path in (tmp_path / "nope.json", broken, utf16):
        assert main(["validate", str(path)]) == 2
        err = capsys.readouterr().err.splitlines()
        assert len(err) == 1 and err[0].startswith(f"[sure-aibom] error: cannot read {path} (")


def test_validate_expands_a_leading_tilde_in_the_bom_path(tmp_path, monkeypatch, capsys):
    """셸이 펼치지 않은 ~ (따옴표 안) 를 핸들러가 홈 폴더로 펼쳐서 service 에 넘긴다."""
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "bom.json").write_text('{"bomFormat": "CycloneDX", "specVersion": "1.7", "version": 1}', encoding="utf-8")
    assert main(["validate", "~/bom.json"]) == 0
    assert capsys.readouterr().err.splitlines() == [f"[sure-aibom] Valid against the CycloneDX 1.7 schema: {tmp_path / 'bom.json'}"]


def test_scan_without_an_output_path_writes_the_bom_to_stdout(tmp_path, monkeypatch, capsys):
    """-o 를 주지 않으면 BOM 은 표준출력으로 나가고, 단계 줄과 요약 줄은 표준에러로 나간다."""
    monkeypatch.setattr(syft_engine, "_run_syft", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": [
        {"bom-ref": "pkg:pypi/numpy@1.0", "type": "library", "name": "numpy", "version": "1.0", "purl": "pkg:pypi/numpy@1.0"}]})
    monkeypatch.setattr(cdxgen_engine, "_run_cdxgen", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": []})
    assert main(["scan", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert [c["name"] for c in json.loads(captured.out)["components"]] == ["numpy"]
    assert captured.err.splitlines()[-1].startswith("[sure-aibom] Wrote stdout (1 component: ")


def test_scan_reports_an_output_path_it_cannot_write(tmp_path, monkeypatch, capsys):
    """-o 경로에 쓸 수 없으면(그 이름의 폴더가 있다) 그 이유 한 줄을 찍고 2 로 끝낸다. Wrote 줄은 찍지 않는다."""
    monkeypatch.setattr(syft_engine, "_run_syft", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": []})
    monkeypatch.setattr(cdxgen_engine, "_run_cdxgen", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": []})
    (tmp_path / "out").mkdir()
    assert main(["scan", str(tmp_path), "-o", str(tmp_path / "out")]) == 2
    err = capsys.readouterr().err.splitlines()
    assert err[-1].startswith(f"[sure-aibom] error: cannot write {tmp_path / 'out'} (")
    assert not any(line.startswith("[sure-aibom] Wrote") for line in err)


def test_the_scan_service_reports_a_spec_of_the_other_format_and_picks_the_default_when_none_is_given(tmp_path, capsys):
    """명령줄을 거치지 않고 service 를 불러도, 형식에 맞지 않는 spec 은 오류로 돌려주고, spec 을 주지 않으면 그 형식의 기본으로 간다."""
    result = scan_service.scan(str(tmp_path), [], "cyclonedx", "3.0.1", None)
    assert (result.status, result.message, result.errors) == ("error", "", ["3.0.1 is not a cyclonedx spec (use 1.7 or v0.6)"])
    result = scan_service.scan(str(tmp_path / "nowhere"), [], "spdx", None, None)
    assert (result.status, result.errors) == ("error", [f"target not found: {tmp_path / 'nowhere'}"])
    assert capsys.readouterr().err == ""


def test_scan_expands_a_leading_tilde_in_the_target_data_and_output_paths(tmp_path, monkeypatch, capsys):
    """셸이 펼치지 않은 ~ (따옴표 안, --output=~/x) 를 핸들러가 홈 폴더로 펼쳐서 service 에 넘긴다. BOM 은 현재 폴더에 ~ 라는 폴더를 만들지 않고 홈 폴더 아래에 쓴다."""
    home, cwd = tmp_path / "home", tmp_path / "cwd"
    (home / "project").mkdir(parents=True)
    (home / "data").mkdir()
    (home / "data" / "train.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    cwd.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(syft_engine, "_run_syft", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": []})
    monkeypatch.setattr(cdxgen_engine, "_run_cdxgen", lambda target, workdir: {"bomFormat": "CycloneDX", "specVersion": "1.7", "components": []})
    assert main(["scan", "~/project", "--data", "~/data", "--output=~/out/bom.json"]) == 0
    err = capsys.readouterr().err.splitlines()
    assert err[0] == f"[sure-aibom] Generating CycloneDX 1.7 for {home / 'project'}, data from {home / 'data'}"
    assert err[-1].startswith(f"[sure-aibom] Wrote {home / 'out' / 'bom.json'} (")
    assert "data" in [c["name"] for c in json.loads((home / "out" / "bom.json").read_text(encoding="utf-8"))["components"]]
    assert not (cwd / "~").exists()


def _boom(*args, **kwargs):
    raise KeyError("bom-ref")


@pytest.mark.parametrize("argv, module, name", [
    (["scan", "./project"], scan_service, "resolve_spec"),
    (["validate", "bom.json"], validate_service, "read_json"),
])
def test_an_unexpected_exception_is_one_error_line_and_exits_1(argv, module, name, monkeypatch, capsys):
    """service 함수 안에서 예상하지 못한 예외가 나면 traceback 대신 오류 줄 한 줄을 찍고 1 로 끝낸다."""
    monkeypatch.setattr(module, name, _boom)
    monkeypatch.delenv("SURE_AIBOM_DEBUG", raising=False)
    assert main(argv) == 1
    captured = capsys.readouterr()
    assert captured.err == "[sure-aibom] error: unexpected error: KeyError: 'bom-ref'\n"
    assert captured.out == ""


def test_sure_aibom_debug_adds_the_traceback_below_the_error_line(monkeypatch, capsys):
    """환경 변수 SURE_AIBOM_DEBUG 가 있으면 오류 줄 아래에 traceback 도 찍는다. 종료 코드는 같다."""
    monkeypatch.setattr(scan_service, "resolve_spec", _boom)
    monkeypatch.setenv("SURE_AIBOM_DEBUG", "1")
    assert main(["scan", "./project"]) == 1
    lines = capsys.readouterr().err.splitlines()
    assert lines[0] == "[sure-aibom] error: unexpected error: KeyError: 'bom-ref'"
    assert lines[1] == "Traceback (most recent call last):"
    assert lines[-1] == "KeyError: 'bom-ref'"
