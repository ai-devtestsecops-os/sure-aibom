"""json_file — JSON 파일 읽기와 쓰기. 임시 폴더의 파일과 표준출력으로 확인한다."""
import os
import sys

import pytest

from sure_aibom.utils.exceptions import StopError
from sure_aibom.utils.json_file import read_json, write_json


def test_write_json_writes_the_file_and_makes_missing_folders(tmp_path):
    out = tmp_path / "a" / "b" / "bom.json"
    write_json({"이름": "값"}, str(out))
    assert out.read_text(encoding="utf-8") == '{\n  "이름": "값"\n}\n'            # 두 칸 들여쓰기, 한글은 그대로, 끝에 줄바꿈


def test_write_json_without_a_path_writes_to_stdout(capsys):
    write_json({"a": 1}, None)
    captured = capsys.readouterr()
    assert captured.out == '{\n  "a": 1\n}\n' and captured.err == ""


def test_write_json_ends_quietly_when_the_reader_of_stdout_has_gone(monkeypatch):
    for value in ({"a": 1}, {"a": ["x" * 100] * 2000}):                           # 버퍼에 남는 작은 출력, 파이프보다 큰 출력
        read_end, write_end = os.pipe()
        os.close(read_end)                                                        # 받는 쪽이 먼저 닫힌다
        with os.fdopen(write_end, "w", encoding="utf-8") as stdout:
            monkeypatch.setattr(sys, "stdout", stdout)
            assert write_json(value, None) is None
            stdout.flush()                                                        # 남은 것을 내보내도 오류가 없다


def test_write_json_raises_the_reason_it_could_not_write(tmp_path):
    write_json({"a": 1}, str(tmp_path / "bom.json"))                              # 썼으면 조용히 끝난다
    (tmp_path / "file").write_text("x", encoding="utf-8")
    for path in (tmp_path, tmp_path / "file" / "bom.json"):                       # 그 이름의 폴더가 있다, 윗 경로가 파일이다
        with pytest.raises(StopError) as stopped:
            write_json({"a": 1}, str(path))
        assert len(stopped.value.reasons) == 1 and stopped.value.reasons[0].startswith(f"cannot write {path} (")


def test_read_json_returns_the_value_or_raises_the_reason_it_could_not_be_read(tmp_path):
    good = tmp_path / "good.json"
    good.write_text('{"a": 1}', encoding="utf-8")
    assert read_json(str(good)) == {"a": 1}
    broken = tmp_path / "broken.json"
    broken.write_text("{", encoding="utf-8")
    utf16 = tmp_path / "utf16.json"
    utf16.write_text('{"a": 1}', encoding="utf-16")
    for path in (tmp_path / "nope.json", broken, utf16):                        # 없는 파일, JSON 이 아닌 파일, UTF-8 이 아닌 파일
        with pytest.raises(StopError) as stopped:
            read_json(str(path))
        assert len(stopped.value.reasons) == 1 and stopped.value.reasons[0].startswith(f"cannot read {path} (")
