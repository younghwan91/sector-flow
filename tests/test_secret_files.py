"""증권사 키 파일은 git 이 무시한다 — 이 레포는 공개라 한 번 올라간 키는 이력에서 지워도 API 로 남는다(AUDIT_MASTER H-2).

``docs/byo/quickstart.md`` 는 ``kiwoom.env``·``kis.env`` 같은 키 파일을 만들라고 한다. 레포 루트에서 그 안내를
따른 기여자가 ``git add .`` 해도 키가 스테이징되지 않아야 한다. ``.env.example`` 은 계속 추적한다.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
#: 안내 문서가 만들라고 하는 이름들과, 하위 폴더에 둔 경우.
KEY_FILES = ("kiwoom.env", "kis.env", "ls.env", "toss.env", "db.env", "nh.env", ".env", "keys/kiwoom.env")


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True)


def _need_git() -> None:
    if _git("rev-parse", "--is-inside-work-tree").returncode != 0:
        pytest.skip("git 저장소가 아니다(배포 트리?) — 무시 규칙은 git 이 판정한다")


@pytest.mark.parametrize("name", KEY_FILES)
def test_broker_key_files_are_ignored(name):
    _need_git()
    got = _git("check-ignore", "-q", "--no-index", name)
    assert got.returncode == 0, f"{name} 를 git 이 무시하지 않는다 — .gitignore 에 키 파일 규칙이 있어야 한다"


# mutation-exempt: 추적 목록을 보는 검사라 소스에 주입할 곳이 없다 — 무시 규칙 자체는 위 검사의 변이가 지킨다
def test_no_key_file_is_tracked_and_the_example_still_is():
    _need_git()
    tracked = _git("ls-files").stdout.split()
    assert ".env.example" in tracked
    assert [p for p in tracked if p.endswith(".env")] == []
