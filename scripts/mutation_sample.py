#!/usr/bin/env python3
"""무작위 변이 표본 — **선언 안 한** 변이에 검사가 얼마나 무나.

``tests/mutations.toml`` 은 "적어둔 버그는 잡힌다" 만 말한다. 여기서는 소스의 AST 에서 변이(비교·논리·산술 연산자, 숫자 +1,
``if`` 부정, ``return None``)를 무작위로 뽑아 실제로 주입하고 pytest 가 빨개지는지 본다. 실행된 적 없는 줄은 뽑지 않는다
(커버리지가 이미 말한다). 결과와 판단은 ``docs/validation/2026-11-09-mutation-sample.md``.

    uv run --extra dev pytest -q --cov --cov-report=json:coverage.json     # 뽑을 줄을 고르는 데 쓴다
    uv run --extra dev python scripts/mutation_sample.py --seed 8 --per 25 --workers 6 --out /임시/s8.json \\
        [--deselect 노드ID] [--base main]
    uv run --extra dev python scripts/mutation_sample.py --replay /임시/s8.json --workers 6 --out /임시/s8b.json

주입은 **HEAD 의 임시 클론**(``$TMPDIR``)에서 한다 — 작업 트리·운영 체크아웃·다른 워크트리를 건드리지 않는다. 변이마다 먼저 그
묶음의 검사(:data:`GROUPS`)만, 살아남으면 전체 pytest 를 돈다. 판정: ``killed``(pytest 종료코드 1) · ``survived``(0) · ``timeout`` ·
``invalid``(수집 오류 등 — 변이가 문법·import 를 깨뜨렸다, 잡힌 것으로 세지 않는다. 메모리 상한에 닿은 것도 여기다: ``rc`` 가 ``"memory"``).

**거짓 잡힘을 세지 않는다.** 표본 숫자가 부풀면 도구가 없는 것만 못하다. 그래서 (1) 소스 글자를 보는 검사(:data:`SHALLOW` — 앵커·인용
대조)는 돌리지 않고, (2) 잡았다는 검사를 **변이를 뺀 트리에서 다시 돌려** 거기서도 빨가면(부하 탓 등) 그 검사를 빼고 다시 판정한다
(``flaky`` 에 적는다), (3) ``TMPDIR`` 를 클론 밖에 둔다 — 클론 안이면 "git 밖" 을 전제한 검사가 빨개진다. 무한 루프로 메모리를 먹는
변이가 머신을 흔들지 않게 검사 프로세스에 메모리 상한(``scripts/memcap.py``)을 건다.

표본은 시드와 코드에 달렸다(코드·커버리지가 바뀌면 같은 시드도 다른 변이를 뽑는다) — 같은 변이를 다시 돌리려면 ``--replay``.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures as cf
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # scripts/ 는 패키지가 아니다
import memcap  # noqa: E402 — 검사 프로세스의 메모리 상한

REPO = Path(__file__).resolve().parent.parent
_COLLECT = ("dart", "kiwoom", "fetch", "shares", "write", "busy", "auth", "run", "equiv")
#: 묶음 → (대상 파일, 먼저 돌릴 검사, 바뀐 줄만 뽑을까). 리뷰 표본(2026-11-09)과 같은 네 묶음이다.
GROUPS: dict[str, tuple[list[str], list[str], bool]] = {
    "digest": (["scripts/digest.py"], ["tests/test_digest.py", "tests/test_artifact_contracts.py"], False),
    "trust": (["scripts/trust_page.py"], ["tests/test_trust_page.py", "tests/test_artifact_contracts.py",
                                          "tests/test_serve_reports.py"], False),
    "collect": ([f"src/sectorflow/collect/{n}.py" for n in _COLLECT],
                ["tests/test_collect_backfill.py", "tests/test_collect_busy.py", "tests/test_collect_dart.py",
                 "tests/test_collect_equiv.py", "tests/test_collect_fetch.py", "tests/test_collect_kiwoom.py",
                 "tests/test_collect_shares.py", "tests/test_collect_transport.py"], False),
    "stock_diff": (["scripts/sector_flow.py", "scripts/verify_report.py", "scripts/sector_numbers.py",
                    "scripts/seed_revisions.py"],
                   ["tests/test_streaks_revisions.py", "tests/test_web_render.py", "tests/test_payload_today.py",
                    "tests/test_verifier_depth.py"], True),
}
CMP = {ast.Gt: ">=", ast.GtE: ">", ast.Lt: "<=", ast.LtE: "<", ast.Eq: "!=", ast.NotEq: "==",
       ast.In: "not in", ast.NotIn: "in", ast.Is: "is not", ast.IsNot: "is"}
ARITH = {ast.Add: "-", ast.Sub: "+", ast.Mult: "/", ast.Div: "*"}
#: 소스 글자를 대조하는 검사 — 줄이 바뀌면 동작과 무관하게 빨개진다. 이걸로 잡힌 것은 잡힌 것이 아니다.
SHALLOW = ("tests/test_mutation_spec.py", "tests/test_docs_refs.py")


def mutants(source: str, path: str, executed: set[int] | None = None,
            only: set[int] | None = None) -> list[dict[str, Any]]:
    """``source`` 에서 뽑을 수 있는 변이 전부. 열은 바이트 기준(``ast`` 와 같다). 줄을 넘는 식은 뺀다.

    Args:
        source: 파이썬 소스 텍스트.
        path: 레포 뿌리 기준 파일 경로(변이의 ``file`` 로 적는다).
        executed: 실행된 줄 번호. None 이면 거르지 않는다.
        only: 이 줄들에서만 뽑는다. None 이면 거르지 않는다.

    Returns:
        변이 사전 목록 — ``file``·``line``·``c0``·``c1``(바이트 열)·``old``·``new``·``kind``·``text``.

    Raises:
        SyntaxError: 소스를 파싱하지 못하면.
    """
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    out: list[dict] = []

    def add(lno: int, c0: int, c1: int, new: str, kind: str) -> None:
        """거르기를 지난 자리에서 글자가 실제로 바뀌면 변이 하나를 더한다.

        Args:
            lno: 줄 번호(1부터).
            c0: 바꿀 구간의 시작 바이트 열.
            c1: 바꿀 구간의 끝 바이트 열.
            new: 넣을 글자.
            kind: 변이 종류(``cmp``·``bool``·``arith``·``const``·``negif``·``retnone``).
        """
        if (executed is not None and lno not in executed) or (only is not None and lno not in only):
            return
        old = lines[lno - 1].encode()[c0:c1].decode()
        if old != new:
            out.append({"file": path, "line": lno, "c0": c0, "c1": c1, "old": old, "new": new, "kind": kind,
                        "text": lines[lno - 1].strip()[:150]})

    def between(a: ast.expr, b: ast.expr) -> str:
        """두 식 사이의 글자(연산자 자리)를 앞뒤 공백 없이 돌려준다.

        Args:
            a: 왼쪽 식.
            b: 오른쪽 식(``a`` 가 끝나는 줄에서 시작해야 한다).

        Returns:
            ``a`` 끝과 ``b`` 시작 사이의 글자.
        """
        return lines[a.end_lineno - 1].encode()[a.end_col_offset:b.col_offset].decode().strip()

    for n in ast.walk(tree):
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP:
            a, b = n.left, n.comparators[0]
            if a.end_lineno == b.lineno:
                add(a.end_lineno, a.end_col_offset, b.col_offset, f" {CMP[type(n.ops[0])]} ", "cmp")
        elif isinstance(n, ast.BoolOp) and len(n.values) == 2:
            a, b = n.values
            if a.end_lineno == b.lineno and between(a, b) in ("and", "or"):          # 괄호가 끼면 뺀다
                add(a.end_lineno, a.end_col_offset, b.col_offset, " or " if between(a, b) == "and" else " and ", "bool")
        elif isinstance(n, ast.BinOp) and type(n.op) in ARITH:
            a, b = n.left, n.right
            if (a.end_lineno == b.lineno and between(a, b) in ("+", "-", "*", "/")
                    and not (isinstance(a, ast.Constant) and isinstance(a.value, str))
                    and not isinstance(a, ast.JoinedStr) and not isinstance(b, ast.JoinedStr)):
                add(a.end_lineno, a.end_col_offset, b.col_offset, f" {ARITH[type(n.op)]} ", "arith")
        elif isinstance(n, ast.Constant) and type(n.value) in (int, float) and n.lineno == n.end_lineno:
            add(n.lineno, n.col_offset, n.end_col_offset, repr(n.value + 1), "const")
        elif isinstance(n, ast.If) and n.test.lineno == n.test.end_lineno:
            t = n.test
            add(t.lineno, t.col_offset, t.end_col_offset,
                "not (" + lines[t.lineno - 1].encode()[t.col_offset:t.end_col_offset].decode() + ")", "negif")
        elif (isinstance(n, ast.Return) and n.value is not None and n.lineno == n.end_lineno
              and not (isinstance(n.value, ast.Constant) and n.value.value is None)):
            add(n.value.lineno, n.value.col_offset, n.value.end_col_offset, "None", "retnone")
    return out


def apply_mutant(root: Path, m: dict[str, Any]) -> bytes:
    """주입하고 원본 바이트를 돌려준다. 그 자리가 ``old`` 가 아니면 코드가 바뀐 것이다 — ``ValueError``.

    Args:
        root: 주입할 체크아웃의 뿌리.
        m: 변이 사전(:func:`mutants`).

    Returns:
        주입 전 파일의 원본 바이트.

    Raises:
        ValueError: 그 자리의 글자가 ``old`` 와 다르면.
    """
    p = root / m["file"]
    orig = p.read_bytes()
    lines = orig.split(b"\n")
    ln = lines[m["line"] - 1]
    if ln[m["c0"]:m["c1"]].decode() != m["old"]:
        raise ValueError(f"{m['file']}:{m['line']} 자리가 표본과 다르다 — 코드가 바뀌었다")
    lines[m["line"] - 1] = ln[:m["c0"]] + m["new"].encode() + ln[m["c1"]:]
    p.write_bytes(b"\n".join(lines))
    return orig


def verdict(rc: "int | str") -> str:
    """pytest 종료코드를 판정 이름으로 바꾼다.

    Args:
        rc: pytest 종료코드, 또는 ``"timeout"``·``"memory"``·``"invalid"``.

    Returns:
        ``survived``(0)·``killed``(1)·``timeout``, 그 밖은 ``invalid``.
    """
    return {0: "survived", 1: "killed", "timeout": "timeout"}.get(rc, "invalid")


def first_failure(stdout: str) -> str:
    """요약의 첫 ``FAILED``·``ERROR`` 줄의 nodeid. 없으면 빈 문자열.

    Args:
        stdout: pytest 의 표준 출력.

    Returns:
        첫 실패 검사의 nodeid, 없으면 빈 문자열.
    """
    for ln in stdout.splitlines():
        if ln.startswith(("FAILED ", "ERROR ")):
            return ln.split(" ", 1)[1].split(" - ", 1)[0].strip()
    return ""


def pytest_once(root: Path, tmp: Path, tests: list[str], deselect: list[str], timeout: int) -> tuple["int | str", str]:
    """메모리 상한을 건 pytest 를 한 번 돌린다. 소스 글자를 보는 검사(:data:`SHALLOW`)는 뺀다.

    Args:
        root: pytest 를 돌릴 체크아웃의 뿌리.
        tmp: 이번 실행의 ``TMPDIR``. 끝나면 지운다.
        tests: 돌릴 검사 경로·nodeid. 비면 전체.
        deselect: 뺄 nodeid.
        timeout: 상한(초).

    Returns:
        (종료코드 또는 ``"timeout"``·``"memory"``, 첫 실패 nodeid).
    """
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONPATH": f"{root}/src{os.pathsep}{root}", "PYTHONDONTWRITEBYTECODE": "1",
           "TMPDIR": str(tmp)}
    env.pop("KR_QUANT_DB", None)
    cmd = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "--no-header", "--tb=short", *tests]
    for f in SHALLOW:
        if (root / f).exists():
            cmd += ["--ignore", f]
    for d in deselect:
        cmd += ["--deselect", d]
    try:
        p = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=timeout,
                           preexec_fn=memcap.cap_memory)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if memcap.hit_cap(p.returncode, p.stdout + p.stderr):
        return "memory", first_failure(p.stdout)      # 상한에 닿은 빨강은 검사가 잡은 것이 아니다
    return p.returncode, first_failure(p.stdout)


def _pytest_with_confirm(root: Path, tmp: Path, m: dict[str, Any], orig: bytes, mutated: bytes, tests: list[str],
                         deselect: list[str], timeout: int, flaky: list[str]) -> tuple["int | str", str]:
    """주입한 채 돌리고, 잡았으면 원본에서 그 검사를 다시 본다. 원본에서도 빨간 검사는 빼고 다시 돈다(세 번까지).

    Args:
        root: 주입한 체크아웃의 뿌리.
        tmp: pytest 의 ``TMPDIR``.
        m: 변이 사전.
        orig: 원본 파일 바이트(재확인할 때 잠시 되돌린다).
        mutated: 주입한 파일 바이트(재확인 뒤 다시 넣는다).
        tests: 돌릴 검사. 비면 전체.
        deselect: 뺄 nodeid.
        timeout: 한 pytest 의 상한(초).
        flaky: 원본에서도 빨간 검사를 덧붙일 목록(호출자의 것을 고친다).

    Returns:
        (종료코드 또는 ``"timeout"``·``"memory"``·``"invalid"``, 첫 실패 nodeid).
    """
    p = root / m["file"]
    skip = list(deselect)
    for _ in range(3):
        rc, first = pytest_once(root, tmp, tests, skip, timeout)
        if rc != 1 or not first:
            return rc, first
        p.write_bytes(orig)
        clean, _f = pytest_once(root, tmp, [first], [], timeout)
        p.write_bytes(mutated)
        if clean == 0:
            return 1, first
        flaky.append(first)
        skip.append(first)
    return "invalid", first


def judge(root: Path, m: dict[str, Any], deselect: list[str], timeout: int,
          tmp: "Path | None" = None) -> dict[str, Any]:
    """묶음 검사 → 살아남으면 전체 pytest. 소스는 무슨 일이 있어도 되돌린다.

    Args:
        root: 주입할 체크아웃의 뿌리.
        m: 변이 사전(``tests`` 에 묶음 검사가 있다).
        deselect: 뺄 nodeid.
        timeout: 한 pytest 의 상한(초).
        tmp: pytest 의 ``TMPDIR``. None 이면 시스템 임시 폴더 아래.

    Returns:
        변이 사전에 ``rc``·``verdict``·``stage``(``group``·``full``)·``first``·``flaky``·``dt``(초)를 더한 사전.

    Raises:
        ValueError: 변이 자리가 표본과 다르면(:func:`apply_mutant`).
    """
    t0 = time.monotonic()
    tmp = tmp or Path(tempfile.gettempdir()) / f"sf-mutsample-{root.name}-tmp"
    orig = apply_mutant(root, m)
    mutated = (root / m["file"]).read_bytes()
    flaky: list[str] = []
    try:
        rc, first = _pytest_with_confirm(root, tmp, m, orig, mutated, m["tests"], deselect, timeout, flaky)
        stage = "group"
        if rc == 0:
            rc, first = _pytest_with_confirm(root, tmp, m, orig, mutated, [], deselect + flaky, timeout, flaky)
            stage = "full"
    finally:
        (root / m["file"]).write_bytes(orig)
    return {**m, "rc": rc, "verdict": verdict(rc), "stage": stage, "first": first[:150], "flaky": flaky,
            "dt": round(time.monotonic() - t0, 1)}


def changed_lines(root: Path, base: str, path: str) -> set[int]:
    """``base`` 와 ``HEAD`` 사이에 한 파일에서 더해진 줄 번호.

    Args:
        root: 레포 뿌리.
        base: 기준 커밋.
        path: 레포 뿌리 기준 파일 경로.

    Returns:
        새 파일 기준 줄 번호 집합.
    """
    d = subprocess.run(["git", "diff", "-U0", base, "HEAD", "--", path], cwd=root, capture_output=True, text=True).stdout
    out: set[int] = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", d, re.M):
        s, n = int(m.group(1)), int(m.group(2) or 1)
        out |= set(range(s, s + n))
    return out


def draw(root: Path, cov: dict[str, Any], seed: int, per: int, base: str,
         groups: "dict[str, tuple[list[str], list[str], bool]]" = GROUPS
         ) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """묶음마다 ``per`` 개. 연산자 종류를 고르게 맞추지 않는다 — 코드에 있는 비율 그대로.

    Args:
        root: 레포 뿌리.
        cov: ``coverage json`` 출력(실행된 줄만 뽑는다).
        seed: 난수 시드.
        per: 묶음마다 뽑을 변이 수.
        base: 바뀐 줄만 뽑는 묶음의 기준 커밋.
        groups: 묶음 → (대상 파일, 먼저 돌릴 검사, 바뀐 줄만 뽑을까).

    Returns:
        (``group``·``tests`` 를 더한 변이 표본, 묶음 → 뽑을 수 있던 변이 수).
    """
    rnd = random.Random(seed)
    sample, sizes = [], {}
    for g, (files, tests, diff_only) in groups.items():
        pool: list[dict] = []
        for f in files:
            executed = set(cov["files"].get(f, {}).get("executed_lines", []))
            only = changed_lines(root, base, f) if diff_only else None
            pool += mutants((root / f).read_text("utf-8"), f, executed, only)
        sizes[g] = len(pool)
        rnd.shuffle(pool)
        sample += [{**m, "group": g, "tests": tests} for m in pool[:per]]
    return sample, sizes


def clone_at_head(repo: Path, dst: Path) -> Path:
    """레포의 HEAD 를 하드링크 없이 복제한다.

    Args:
        repo: 복제할 레포.
        dst: 복제본 폴더.

    Returns:
        ``dst``.

    Raises:
        subprocess.CalledProcessError: ``git clone`` 이 실패하면.
    """
    subprocess.run(["git", "clone", "-q", "--no-hardlinks", str(repo), str(dst)], check=True)
    return dst


def run_all(sample: list[dict[str, Any]], repo: Path, workers: int, deselect: list[str], timeout: int,
            work: Path) -> list[dict[str, Any]]:
    """작업자마다 클론을 하나씩 두고 표본을 나눠 판정한다. 판정마다 한 줄을 찍는다.

    Args:
        sample: 변이 표본.
        repo: 복제할 레포.
        workers: 동시 작업자(클론) 수.
        deselect: 뺄 nodeid.
        timeout: 한 pytest 의 상한(초).
        work: 클론과 임시 폴더를 둘 작업 폴더.

    Returns:
        표본 순서대로의 판정 사전(:func:`judge`).
    """
    q: "queue.Queue[Path]" = queue.Queue()
    for i in range(workers):
        q.put(clone_at_head(repo, work / f"w{i}"))

    def job(m: dict[str, Any]) -> dict[str, Any]:
        """빈 클론 하나를 빌려 변이 하나를 판정하고 돌려놓는다.

        Args:
            m: 변이 사전.

        Returns:
            판정 사전(:func:`judge`).
        """
        root = q.get()
        try:
            r = judge(root, m, deselect, timeout, work / f"{root.name}.tmp")
        finally:
            q.put(root)
        print(r["group"], r["verdict"], r["stage"], r["file"], r["line"], repr(r["old"]), "->", repr(r["new"]),
              r["dt"], flush=True)
        return r

    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(job, sample))


def main(argv: list[str] | None = None) -> int:
    """명령행 진입점. 표본을 뽑거나(``--replay`` 면 다시 읽어) 판정하고 ``--out`` 에 적는다.

    Args:
        argv: 명령행 인자. None 이면 ``sys.argv[1:]``.

    Returns:
        종료 코드 0.

    Raises:
        SystemExit: 인자가 잘못되면 argparse 가 낸다.
    """
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, default=8)
    ap.add_argument("--per", type=int, default=25, help="묶음마다 뽑을 변이 수")
    ap.add_argument("--cov", default="coverage.json", help="`pytest --cov --cov-report=json:` 출력(뽑을 줄을 고른다)")
    ap.add_argument("--base", default="main", help="바뀐 줄만 뽑는 묶음의 기준")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=900, help="한 pytest 의 상한(초)")
    ap.add_argument("--deselect", action="append", default=[], help="이미 빨간 검사(잡힌 것으로 세지 않게)")
    ap.add_argument("--replay", help="이전 --out 파일의 변이를 그대로 다시 돈다")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.replay:
        sample = [{k: m[k] for k in ("file", "line", "c0", "c1", "old", "new", "kind", "text", "group", "tests")}
                  for m in json.loads(Path(a.replay).read_text("utf-8"))]
    else:
        cov = json.loads(Path(a.cov).read_text("utf-8"))
        sample, sizes = draw(REPO, cov, a.seed, a.per, a.base)
        print(f"뽑을 수 있는 변이 {sizes} · 표본 {len(sample)}", flush=True)
    work = Path(tempfile.mkdtemp(prefix="sf-mutsample-"))
    try:
        res = run_all(sample, REPO, a.workers, a.deselect, a.timeout, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=0), "utf-8")
    print(dict(Counter(r["verdict"] for r in res)))
    flakes = Counter(f for r in res for f in r["flaky"])
    if flakes:
        print(f"원본에서도 빨갛던 검사(잡힘으로 안 셌다): {dict(flakes)}")
    for r in res:
        if r["rc"] == "memory":
            print(f"메모리 상한(잡힘 아님) {r['file']}:{r['line']} {r['old']!r} -> {r['new']!r} | {r['text'][:100]}")
        if r["verdict"] == "survived":
            print(f"생존 {r['file']}:{r['line']} {r['old']!r} -> {r['new']!r} | {r['text'][:100]}")
    return 0


if __name__ == "__main__":
    memcap.watch_tree()                       # 프로세스별 상한은 트리를 못 본다
    sys.exit(main())
