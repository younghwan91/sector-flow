#!/usr/bin/env python3
"""변경 줄 커버리지 — merge-base 이후 **바뀐 줄**이 테스트로 실행됐는가(CI 관문).

전체 커버리지는 오래된 코드의 빚이 섞여 PR 마다 판단할 수 없다. 여기서는 이 브랜치가 더하거나
고친 ``src/``·``scripts/`` 의 파이썬 줄만 센다. 실행 가능한 줄(coverage 가 센 줄) 중 실행된 몫이
``--min`` 미만이면 실패한다. 리포트 단계·검증기는 테스트가 서브프로세스로 돌리므로 커버리지는
``pyproject.toml`` 의 ``patch = ["subprocess"]`` 로 거기까지 잰다.

사용::

    uv run pytest -q --cov --cov-report=json:coverage.json
    uv run python scripts/diff_coverage.py --base origin/main --json coverage.json --min 80

coverage 가 모르는 바뀐 파일(어느 테스트도 import 하지 않은 새 파일)은 **실행 가능한 줄을 직접 세어**
전부 안 덮인 것으로 친다 — 측정 안 된 파일을 빼고 세면 아무도 안 돌린 새 스크립트가 통과한다.

줄을 잴 수 없는 ``.sh``·``.html``(크론 배치·화면 템플릿)은 **변이**로 대신 본다. 바뀐 파일을 대상으로 하는 변이가
``tests/mutations.toml`` 에 하나도 없으면 실패한다 — 그 파일의 버그를 잡는 검사가 있는지 아무도 모르는 상태다.

**결과는 격리된 체크아웃에서만 믿는다.** ``pytest --cov`` 는 시작할 때 ``.coverage.*`` 를 지운다. 같은 폴더에서 다른
``--cov`` 가 돌면 먼저 돌던 쪽의 서브프로세스 측정이 통째로 사라져 커버리지가 낮게 나온다(2026-11-09 리뷰의
``report_cli.py`` 47.8%). ``tests/conftest.py`` 가 그 겹침을 실패로 끝낸다.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOTS = ("src/", "scripts/")
#: 줄 커버리지를 잴 수 없어 변이 유무로 보는 파일.
UNMEASURABLE = (".sh", ".html")


def git(*args: str, cwd: Path | None = None) -> str:
    """경로 따옴표를 끈 git 을 불러 표준 출력을 돌려준다.

    Args:
        *args: ``git`` 뒤에 붙일 인자.
        cwd: git 을 돌릴 폴더. None 이면 현재 폴더.

    Returns:
        git 의 표준 출력.

    Raises:
        subprocess.CalledProcessError: git 이 0 이 아닌 코드로 끝나면(``check=True``).
    """
    # quotePath 끄기 — 한글 경로가 "\355\225..." 로 따옴표 쳐져 와서 coverage 의 경로와 안 맞았다.
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=cwd, capture_output=True,
                          text=True, check=True).stdout


def _unquote(path: str) -> str:
    """git 이 특수 문자(따옴표·탭·줄바꿈)가 든 경로를 C 문자열로 감싼 경우 푼다.

    Args:
        path: git 이 찍은 경로(따옴표로 감쌌을 수 있다).

    Returns:
        따옴표·이스케이프를 푼 UTF-8 경로. 감싸지 않았으면 그대로.
    """
    if len(path) >= 2 and path[0] == path[-1] == '"':
        raw = path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
        return raw.encode("latin-1").decode("utf-8")
    return path


def new_files(base: str, cwd: Path | None = None) -> set[str]:
    """merge-base 이후 **새로 생긴** 파일.

    Args:
        base: 기준 브랜치/커밋(``HEAD`` 와의 merge-base 를 쓴다).
        cwd: git 을 돌릴 폴더.

    Returns:
        ``src/``·``scripts/`` 아래 새로 더해진 파일 경로 집합.
    """
    mb = git("merge-base", base, "HEAD", cwd=cwd).strip()
    return {_unquote(p) for p in git("diff", "--name-only", "--diff-filter=A", mb, "--", *ROOTS,
                                     cwd=cwd).splitlines() if p}


def changed_lines(base: str, cwd: Path | None = None) -> dict[str, set[int]]:
    """merge-base(base, HEAD) 이후 바뀐(더해진) 줄 번호 — 새 파일 기준. 작업 트리 변경도 넣는다.

    Args:
        base: 기준 브랜치/커밋.
        cwd: git 을 돌릴 폴더.

    Returns:
        ``.py`` 경로 → 더해진 줄 번호(1부터) 집합. 줄이 없는 파일은 뺀다.
    """
    mb = git("merge-base", base, "HEAD", cwd=cwd).strip()
    diff = git("diff", "-U0", "--no-color", "--no-ext-diff", mb, "--", *ROOTS, cwd=cwd)
    out: dict[str, set[int]] = {}
    path = None
    for ln in diff.splitlines():
        if ln.startswith("+++ "):
            p = _unquote(ln[4:])
            path = p[2:] if p.startswith("b/") else None
            continue
        m = re.match(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", ln)
        if m and path and path.endswith(".py"):
            start, n = int(m.group(1)), int(m.group(2) or 1)
            out.setdefault(path, set()).update(range(start, start + n))
    return {p: s for p, s in out.items() if s}


def changed_unmeasurable(base: str, cwd: Path | None = None) -> set[str]:
    """merge-base 이후 바뀐 ``.sh``·``.html`` (지운 파일 제외).

    Args:
        base: 기준 브랜치/커밋.
        cwd: git 을 돌릴 폴더.

    Returns:
        줄 커버리지를 잴 수 없는 바뀐 파일 경로 집합.
    """
    mb = git("merge-base", base, "HEAD", cwd=cwd).strip()
    names = git("diff", "--name-only", "--diff-filter=d", mb, "--", *ROOTS, cwd=cwd).splitlines()
    return {p for p in map(_unquote, names) if p.endswith(UNMEASURABLE)}


def mutation_targets(root: Path) -> set[str]:
    """``tests/mutations.toml`` 이 주입하는 파일들. 선언이 없으면 빈 집합.

    Args:
        root: 레포 뿌리.

    Returns:
        변이 선언의 ``file``(다중 편집이면 ``edits`` 의 각 ``file``) 집합.
    """
    spec = root / "tests" / "mutations.toml"
    if not spec.is_file():
        return set()
    out: set[str] = set()
    for m in tomllib.loads(spec.read_text("utf-8")).get("mutation", []):
        out.update(e.get("file") for e in m.get("edits") or [m])
    return out


def statement_lines(source: str) -> set[int]:
    """coverage 가 없을 때 쓰는 근사 — 문장이 시작하는 줄(독스트링·함수 머리 포함).

    Args:
        source: 파이썬 소스 텍스트.

    Returns:
        문장이 시작하는 줄 번호 집합.

    Raises:
        SyntaxError: 소스를 파싱하지 못하면 그대로 올린다(호출자가 받는다).
    """
    lines: set[int] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.stmt):
            lines.add(node.lineno)
    return lines


def measure(changed: dict[str, set[int]], cov: dict[str, Any], root: Path) -> list[dict[str, Any]]:
    """파일마다 (바뀐 실행 줄, 그중 실행된 줄, 안 덮인 줄).

    Args:
        changed: 파일 경로 → 바뀐 줄 번호 집합(``changed_lines``).
        cov: ``coverage json`` 출력(``files`` 아래 ``executed_lines``·``missing_lines``).
        root: 레포 뿌리. coverage 가 모르는 파일은 여기서 읽어 직접 센다.

    Returns:
        행 목록. 각 행은 ``path``·``lines``(바뀐 실행 줄)·``hit``(실행된 줄)·``miss``(안 덮인 줄, 정렬)·
        ``measured``(coverage 가 잰 파일인가)를 갖는다. 지운 파일과 바뀐 실행 줄이 없는 파일은 뺀다.
    """
    files = cov.get("files", {})
    rows = []
    for path, lines in sorted(changed.items()):
        f = files.get(path)
        if f is not None:
            executable = set(f["executed_lines"]) | set(f["missing_lines"])
            executed = set(f["executed_lines"])
        else:
            p = root / path
            if not p.exists():
                continue                      # 지운 파일
            try:
                executable = statement_lines(p.read_text("utf-8"))
            except SyntaxError:
                executable = set(lines)
            executed = set()
        mine = lines & executable
        if mine:
            rows.append({"path": path, "lines": mine, "hit": mine & executed,
                         "miss": sorted(mine - executed), "measured": f is not None})
    return rows


def ranges(nums: list[int]) -> str:
    """정렬된 줄 번호를 ``3-5,9`` 꼴의 구간 문자열로 줄인다.

    Args:
        nums: 오름차순 줄 번호.

    Returns:
        쉼표로 이은 구간 문자열. 비면 빈 문자열.
    """
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = n
    if start is not None:
        out.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(out)


def report(rows: list[dict[str, Any]], minimum: float, new: set[str] | None = None,
           new_minimum: float = 50.0) -> tuple[bool, str]:
    """전체 몫이 ``minimum`` 미만이거나, **새 파일** 하나라도 ``new_minimum`` 미만이면 실패.

    새 파일 바닥이 따로 있는 이유: 큰 PR 에서는 아무도 안 돌린 새 스크립트 하나가 전체 80% 안에 묻힌다.

    Args:
        rows: ``measure`` 의 행 목록.
        minimum: 전체 변경 줄 커버리지 하한(%).
        new: 새로 생긴 파일 경로 집합. None 이면 빈 집합.
        new_minimum: 새 파일 하나하나의 커버리지 하한(%).

    Returns:
        (통과 여부, 사람이 읽을 보고문).
    """
    new = new or set()
    total = sum(len(r["lines"]) for r in rows)
    hit = sum(len(r["hit"]) for r in rows)
    if not total:
        return True, "바뀐 실행 줄이 없다 (src/·scripts/ 의 .py) — 통과"
    pct = 100.0 * hit / total
    out = [f"변경 줄 커버리지 {hit}/{total} = {pct:.1f}% (기준 {minimum:g}%)"]
    for r in rows:
        n = len(r["lines"])
        tag = "" if r["measured"] else "  (측정 안 됨 — 어느 테스트도 실행하지 않았다)"
        out.append(f"  {100.0 * len(r['hit']) / n:5.1f}%  {len(r['hit'])}/{n}  {r['path']}{tag}")
        if r["miss"]:
            out.append(f"         안 덮인 줄: {ranges(r['miss'])}")
    thin = [r["path"] for r in rows if r["path"] in new
            and 100.0 * len(r["hit"]) / len(r["lines"]) < new_minimum]
    for p in thin:
        out.append(f"  새 파일 {p} 의 커버리지가 바닥 {new_minimum:g}% 미만이다")
    ok = pct >= minimum and not thin
    out.append("통과" if ok else "실패 — 바뀐 줄을 실행하는 검사를 더하라(테스트가 돌리지 않는 줄은 "
               "이 저장소에서 아무도 확인하지 않은 줄이다)")
    return ok, "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    """명령행 진입점. 변경 줄 커버리지와 잴 수 없는 파일의 변이 유무를 본다.

    Args:
        argv: 명령행 인자. None 이면 ``sys.argv[1:]``.

    Returns:
        종료 코드 — 0 통과, 1 실패, 2 커버리지 결과 파일 없음.

    Raises:
        subprocess.CalledProcessError: git 호출이 실패하면 그대로 올린다.
    """
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="origin/main", help="기준 브랜치/커밋 (merge-base 를 쓴다)")
    ap.add_argument("--json", default="coverage.json", help="`coverage json` 출력")
    ap.add_argument("--min", type=float, default=80.0, help="최소 변경 줄 커버리지(%%)")
    ap.add_argument("--min-new-file", type=float, default=50.0,
                    help="새 파일 하나하나의 최소 커버리지(%%) — 전체 몫에 묻히지 않게")
    a = ap.parse_args(argv)
    root = Path(git("rev-parse", "--show-toplevel").strip())
    if not Path(a.json).is_file():
        # 재지 않고 넘어가면 관문이 없는 것과 같다(CI 가 커버리지 실행을 빠뜨려도 초록이었다).
        print(f"커버리지 결과가 없다: {a.json} — pytest --cov --cov-report=json:{a.json} 을 먼저 돌려라")
        return 2
    cov = json.loads(Path(a.json).read_text("utf-8"))
    ok, text = report(measure(changed_lines(a.base, root), cov, root), a.min,
                      new_files(a.base, root), a.min_new_file)
    print(text)
    blind = sorted(changed_unmeasurable(a.base, root) - mutation_targets(root))
    if blind:
        ok = False
        print("실패 — 줄을 잴 수 없는 바뀐 파일에 변이가 없다(tests/mutations.toml 에 그 파일을 고치는 변이를 더하라):")
        for p in blind:
            print(f"  {p}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
