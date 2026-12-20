"""target — 스캔 대상이 디렉터리인지, 이미지 .tar 인지, 이미지 이름인지 가린다. 도구를 돌리지 않는다."""
import pytest

from sure_aibom.engine.target import check_target, scan_root
from sure_aibom.utils.exceptions import StopError
from sure_aibom.utils.paths import is_archive


def test_is_archive():
    assert is_archive("image.tar") and is_archive("IMG.TAR.GZ") and is_archive("x.tgz")
    assert not is_archive("alpine:3.20") and not is_archive("ghcr.io/org/img@sha256:abc") and not is_archive("./project")


@pytest.mark.parametrize("target", ["./nowhere", "../nowhere", "/no/such/dir", "~/no-such-dir", "C:\\no\\such", "nowhere.tar", "x/NOWHERE.TGZ"])
def test_a_missing_target_given_as_a_path_is_an_error(target):
    with pytest.raises(StopError) as stopped:
        check_target(target)
    assert stopped.value.reasons == [f"target not found: {target}"]


@pytest.mark.parametrize("target", ["alpine:3.20", "ghcr.io/org/img", "ghcr.io/org/img@sha256:abc", "project", "some/dir"])
def test_a_target_that_may_be_an_image_name_is_not_checked(target):
    """이미지 이름도 / 를 담으므로 앞머리(/, ./, ../, ~, 드라이브 문자)와 .tar 로만 경로인지 가린다. 나머지는 받아 봐야 안다."""
    check_target(target)


def test_an_existing_path_is_not_an_error(tmp_path):
    tar = tmp_path / "image.tar"
    tar.write_bytes(b"")
    check_target(str(tmp_path))
    check_target(str(tar))


def test_scan_root_is_the_name_and_kind_of_the_target(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    assert scan_root(str(project)) == ("proj", "directory") and scan_root(f"{project}/") == ("proj", "directory")
    assert scan_root("alpine:3.20") == ("alpine:3.20", "image")                               # 이미지 이름은 준 그대로
    assert scan_root(str(tmp_path / "saved.tar")) == ("saved.tar", "image")                    # .tar 는 파일 이름
    assert scan_root(str(tmp_path / "saved.tar"), "aiapp:demo") == ("aiapp:demo", "image")     # tar 에 적힌 이름이 있으면 그것
    assert scan_root("some-image:latest", "some:tag") == ("some:tag", "image")
