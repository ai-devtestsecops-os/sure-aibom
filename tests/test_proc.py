"""proc — 다른 프로그램이 쓴 출력 파일 읽기. 임시 폴더의 파일로 확인한다."""
import pytest

from sure_aibom.utils.exceptions import RunnerError
from sure_aibom.utils.proc import load_json_file


def test_load_json_file_reads_what_the_tool_wrote(tmp_path):
    out = tmp_path / "syft.cdx.json"
    out.write_text('{"bomFormat": "CycloneDX"}', encoding="utf-8")
    assert load_json_file(out, "syft") == {"bomFormat": "CycloneDX"}


def test_an_output_file_that_is_missing_empty_or_not_json_is_a_tool_failure(tmp_path):
    """도구가 정상 종료했어도 출력 파일을 읽을 수 없으면 그 도구의 실패다 (RunnerError). service 가 그 단계를 실패로 적는다."""
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    for path in (tmp_path / "nope.json", empty):
        with pytest.raises(RunnerError, match="^syft produced no output file$"):
            load_json_file(path, "syft")
    cut = tmp_path / "cut.json"
    cut.write_text('{"bomFormat": "CycloneDX", "components": [', encoding="utf-8")            # 중간에서 끊긴 JSON
    utf16 = tmp_path / "utf16.json"
    utf16.write_text('{"bomFormat": "CycloneDX"}', encoding="utf-16")
    for path in (cut, utf16):
        with pytest.raises(RunnerError, match=r"^syft produced an output file that is not valid JSON \("):
            load_json_file(path, "syft")
