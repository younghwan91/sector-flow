"""리포트 웹 서비스(`scripts/serve_reports.py`) — 실제로 띄워 HTTP 로 두드린다."""
from __future__ import annotations

import gzip
import http.client
import importlib.util
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import threading
from datetime import date
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("serve_reports", REPO / "scripts" / "serve_reports.py")
srv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(srv)


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "reports"
    for d, extra in (("2026-11-05", ["VERIFY_FAILED.txt"]), ("2026-11-06", [])):
        p = r / d
        p.mkdir(parents=True)
        for f in ("numbers.html", "viewer.html", "VERIFY.txt", "payload.json", *extra):
            (p / f).write_text(f"<!DOCTYPE html>{d}/{f}" + "x" * 5000, "utf-8")
    (r / "2026-11-07").mkdir()
    (r / "2026-11-07" / "INCOMPLETE.txt").write_text("수집 미완", "utf-8")
    (r / "2026-11-09.building.123").mkdir()
    (r / "cron.log").write_text("DB 접속 실패 …", "utf-8")
    os.symlink(r / "2026-11-06", r / "latest")
    return r


@pytest.fixture
def get(root):
    srv.Handler.root = str(root)
    s = srv.ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def _get(path, headers=None, method="GET"):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        return r.status, dict(r.getheaders()), r.read()
    yield _get
    s.shutdown()
    s.server_close()


@pytest.mark.parametrize("path", ["/2026-11-06/payload.json", "/cron.log", "/../etc/passwd",
                                  "/2026-11-06/../../cron.log", "/2026-11-09.building.123/numbers.html",
                                  "/latest/../cron.log", "/%2e%2e/cron.log"])
def test_only_the_report_pages_are_served(get, path):
    """페이로드·크론 로그(DB 오류문)·짓는 중인 폴더는 안 나간다."""
    status, _h, body = get(path)
    assert status in (302, 404), (path, status)
    if status == 302:
        assert "cron.log" not in _h["Location"] and ".." not in _h["Location"]
    assert b"DB" not in body


def test_healthz_checks_the_reports_can_be_shown(get, root, monkeypatch):
    """대답만 보는 /healthz 는 루트가 사라지거나 목록이 죽어도 200 이라 serve.sh 가 그대로 둔다."""
    assert get("/healthz")[0] == 200
    monkeypatch.setattr(srv, "index_html", lambda r: 1 / 0)
    status, _, body = get("/healthz")
    assert status == 503 and b"ZeroDivisionError" in body
    monkeypatch.undo()
    shutil.rmtree(root)
    status, _, body = get("/healthz")
    assert status == 503 and b"FileNotFoundError" in body


def test_healthz_fails_when_latest_is_dangling_or_hollow(get, root):
    """목록은 가장 늦은 폴더로 넘어가 멀쩡해 보여 latest 가 끊겨도 200 이었다 — 화면(sw-flow)이 여는 것은 그 링크다."""
    (root / "latest").unlink()
    os.symlink(root / "2026-11-99", root / "latest")
    status, _, body = get("/healthz")
    assert status == 503 and "numbers.html" in body.decode()
    (root / "latest").unlink()
    os.symlink(root / "2026-11-06", root / "latest")
    assert get("/healthz")[0] == 200
    (root / "2026-11-06" / "viewer.html").unlink()
    status, _, body = get("/healthz")
    assert status == 503 and "viewer.html" in body.decode()
    (root / "2026-11-06" / "viewer.html").write_text("")               # 빈 파일도 보여 줄 수 없다
    assert get("/healthz")[0] == 503


def test_healthz_without_a_latest_link_depends_on_whether_reports_exist(get, root):
    """리포트가 있는데 링크만 없으면 고장이다. 아직 아무것도 없는 새 루트(복구 중·새 머신)는 건강하다 — 5분마다 재시작하면 안 된다."""
    (root / "latest").unlink()
    status, _, body = get("/healthz")
    assert status == 503 and "latest 링크가 없다" in body.decode()
    for d in ("2026-11-05", "2026-11-06", "2026-11-07"):
        shutil.rmtree(root / d)
    assert get("/healthz")[0] == 200


def test_single_report_folder_as_root_is_served(tmp_path):
    """데모 폴더를 ``--root`` 로 주면 '리포트가 아직 없다' 와 ``/latest`` 404 가 아니라 그 한 벌을 연다. 원본엔 안 쓴다."""
    one = tmp_path / "sf-demo"
    one.mkdir()
    (one / "numbers.html").write_text("<p>합성</p>", "utf-8")
    (one / "viewer.html").write_text("<p>합성</p>", "utf-8")
    (one / "payload.json").write_text('{"dates": ["2026-10-29", "2026-10-30"]}', "utf-8")
    before = sorted(os.listdir(one))
    view = srv.single_report_root(str(one))
    assert srv.latest_date(view) == "2026-10-30"
    assert "리포트가 아직 없다" not in srv.index_html(view)
    assert srv.latest_problem(view) is None
    assert Path(view, "latest", "numbers.html").read_text("utf-8") == "<p>합성</p>"
    assert sorted(os.listdir(one)) == before


def test_parent_root_is_left_alone_and_a_folder_without_a_date_is_refused(tmp_path, root):
    """기준일 폴더의 부모는 그대로. 한 벌인데 기준일을 못 읽으면 조용히 빈 목록을 내지 않고 안내한다."""
    assert srv.single_report_root(str(root)) == str(root)
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "numbers.html").write_text("x", "utf-8")
    with pytest.raises(SystemExit, match="부모"):
        srv.single_report_root(str(tmp_path / "x"))


def test_quick_start_and_demo_cli_show_the_web_command():
    """데모를 웹으로 여는 명령이 첫 화면에 있어야 한다 — 없어서 첫 독자가 404 를 만났다."""
    readme = (REPO / "README.md").read_text("utf-8")
    quick = readme.split("## Quick start")[1].split("실제 리포트로 보는 길")[0]
    assert "sector-flow-demo --out" in quick and "serve_reports.py --root" in quick
    assert "serve_reports.py --root" in (REPO / "src/sectorflow/demo.py").read_text("utf-8")


def test_latest_redirects_to_the_dated_page(get):
    status, h, _ = get("/latest/viewer.html")
    assert status == 302 and h["Location"] == "/2026-11-06/viewer.html"
    assert get("/latest/")[1]["Location"] == "/2026-11-06/numbers.html"


def test_pages_are_utf8_revalidated_and_gzipped(get):
    status, h, body = get("/2026-11-06/numbers.html", {"Accept-Encoding": "gzip"})
    assert status == 200
    assert h["Content-Type"] == "text/html; charset=utf-8"
    assert h["Cache-Control"] == "no-cache" and h["ETag"]
    assert h["Content-Encoding"] == "gzip" and gzip.decompress(body).startswith(b"<!DOCTYPE html>2026-11-06")
    assert get("/2026-11-06/numbers.html", {"If-None-Match": h["ETag"], "Accept-Encoding": "gzip"})[0] == 304


def test_a_republished_report_is_never_served_from_the_old_copy(get, root):
    """08:20 확정판이 잠정판을 덮은 뒤 — 압축 사본·옛 ETag·옛 수정 시각 어느 길로 와도 새 글을 준다."""
    url, page = "/2026-11-06/numbers.html", root / "2026-11-06" / "numbers.html"
    gz = {"Accept-Encoding": "gzip"}
    _s, old, _b = get(url, gz)
    page.write_text("<!DOCTYPE html>FINAL", "utf-8")
    later = page.stat().st_mtime + 60
    os.utime(page, (later, later))
    for extra in ({}, {"If-None-Match": old["ETag"]}, {"If-Modified-Since": old["Last-Modified"]}):
        status, h, body = get(url, gz | extra)
        assert status == 200 and gzip.decompress(body) == b"<!DOCTYPE html>FINAL", extra
        assert h["ETag"] != old["ETag"]
    assert get(url, gz | {"If-Modified-Since": h["Last-Modified"]})[0] == 304


def test_head_sends_no_body(get):
    status, h, body = get("/2026-11-06/viewer.html", method="HEAD")
    assert status == 200 and body == b"" and int(h["Content-Length"]) > 0


def test_index_marks_latest_failed_and_incomplete(get):
    status, _h, body = get("/")
    page = body.decode()
    assert status == 200
    assert "최신" in page and 'href="/latest/numbers.html"' in page
    assert "검증 실패" in page and "/2026-11-05/VERIFY_FAILED.txt" in page
    assert "수집 미완" in page
    assert "building" not in page


def test_index_warns_when_the_latest_report_is_old(root):
    assert "일 지난 리포트" in srv.index_html(str(root), today=date(2026, 11, 12))
    assert "일 지난 리포트" not in srv.index_html(str(root), today=date(2026, 11, 9))


def test_demo_list_page_says_it_is_synthetic_and_sends_no_one_to_the_cron_log(root):
    """합성 데모를 웹으로 열면 목록이 실 리포트처럼 읽혔고 'cron.log 를 보라' 를 띄웠다."""
    latest = srv.latest_date(str(root))
    (root / latest / "DEMO.txt").write_text("[합성 데모] 숫자·이름 전부 난수\nfingerprint: x\n", "utf-8")
    page = srv.index_html(str(root), today=date(2027, 1, 1))
    assert "<title>[합성 데모] " in page and "data-demo-banner" in page and "숫자·이름 전부 난수" in page
    assert "cron.log" not in page and "평일 18:10" not in page
    assert re.search(r"\.tag\.warn\{[^}]*white-space:normal", page), "긴 경고가 390폭 밖으로 밀린다(409px)"


def test_latest_falls_back_to_the_newest_built_folder(root):
    """링크가 없거나 깨져도 목록·단추가 죽지 않는다 — 짓다 만 폴더(INCOMPLETE 만 있는 날)는 고르지 않는다."""
    (root / "latest").unlink()
    assert srv.latest_date(str(root)) == "2026-11-06"


def test_serve_sh_does_nothing_without_a_tailscale_address(tmp_path):
    """부팅 직후 Tailscale 이 아직 없으면 조용히 다음 크론을 기다린다 — 0 으로 끝나 알림을 안 보낸다."""
    env = {"PATH": str(tmp_path), "HOME": str(tmp_path)}
    (tmp_path / "tailscale").write_text("#!/bin/sh\nexit 1\n")
    (tmp_path / "tailscale").chmod(0o755)
    os.symlink(sys.executable, tmp_path / "python3")
    for tool in ("dirname", "date", "head", "mkdir"):
        os.symlink(f"/usr/bin/{tool}" if os.path.exists(f"/usr/bin/{tool}") else f"/bin/{tool}",
                   tmp_path / tool)
    # 레포의 serve.sh 를 그대로 돌리면 기동 실패 횟수(.serve.misses)가 **이 작업 트리의** reports/ 에 쌓여
    # 12번째마다 1 로 끝났다 — 돌린 횟수에 따라 깨지는 검사였다(2026-11-08). 임시 레포 사본에서 돌린다.
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    for name in ("serve.sh", "serve_reports.py"):
        shutil.copy(REPO / "scripts" / name, repo / "scripts" / name)
    for _ in range(2 * srv.SOFT_FAIL_ALERT_EVERY):
        p = subprocess.run(["/bin/bash", str(repo / "scripts" / "serve.sh")], capture_output=True,
                           text=True, env=env, timeout=10)
        assert "Tailscale 주소가 없다" in p.stdout
        if p.returncode != 0:
            break
    misses = int((repo / "reports" / ".serve.misses").read_text())
    assert misses == srv.SOFT_FAIL_ALERT_EVERY and p.returncode == 1, "한 시간째에 한 번 알려야 한다"
    p = subprocess.run(["/bin/bash", str(repo / "scripts" / "serve.sh")], capture_output=True,
                       text=True, env=env, timeout=10)
    assert p.returncode == 0, p.stderr


def test_soft_failures_alert_once_an_hour_not_every_five_minutes(tmp_path):
    """포트 점유·Tailscale 미기동은 저절로 풀리곤 한다. 5분마다 알리면 하루 288건이다."""
    rcs = [srv.soft_fail(str(tmp_path), "포트") for _ in range(2 * srv.SOFT_FAIL_ALERT_EVERY)]
    assert rcs.count(1) == 2 and rcs[srv.SOFT_FAIL_ALERT_EVERY - 1] == 1


def test_a_taken_port_is_a_soft_failure(tmp_path):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        assert srv.main(["--root", str(tmp_path), "--host", "127.0.0.1", "--port", str(port)]) == 0
    assert (tmp_path / ".serve.misses").read_text() == "1"


def test_sigterm_is_a_clean_exit(tmp_path):
    """재부팅·손으로 끄는 것은 고장이 아니다 — 0 이 아니면 크론 래퍼가 실패로 알린다."""
    p = subprocess.Popen([sys.executable, str(REPO / "scripts" / "serve_reports.py"), "--root", str(tmp_path),
                          "--host", "127.0.0.1", "--port", "0"], stdout=subprocess.PIPE, text=True)
    p.stdout.readline()  # 떴다는 줄
    time.sleep(0.2)
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=10) == 0


def test_idle_connections_do_not_hold_threads_forever():
    assert 0 < srv.Handler.timeout <= 60


def test_an_incomplete_day_leads_to_its_note_not_a_dead_end(get):
    status, h, _ = get("/2026-11-07/")
    assert status == 302 and h["Location"] == "/2026-11-07/INCOMPLETE.txt"
    status, _h, body = get("/2026-11-07/numbers.html")
    assert status == 404 and "INCOMPLETE.txt" in body.decode()


def test_gzip_and_raw_have_different_etags(get):
    a = get("/2026-11-06/viewer.html", {"Accept-Encoding": "gzip"})[1]["ETag"]
    b = get("/2026-11-06/viewer.html")[1]["ETag"]
    assert a != b


def test_a_folder_swap_does_not_404(root, get):
    """배치는 같은 기준일을 옆에 짓고 ``mv`` 두 번으로 바꿔 끼운다 — 그 틈에 온 요청이 404 였다."""
    d = root / "2026-11-06"
    d.rename(root / "2026-11-06.old")
    threading.Timer(0.15, lambda: (root / "2026-11-06.old").rename(d)).start()
    assert get("/2026-11-06/numbers.html")[0] == 200
    (root / "latest").unlink()
    os.symlink(d, root / "latest")


def _row(page: str, d: str) -> str:
    """목록에서 그 기준일의 한 줄(`<li …>…</li>`)."""
    i = page.index(f'<span class="d">{d}</span>')
    return page[page.rindex("<li", 0, i):page.index("</li>", i)]


def test_each_row_says_final_or_provisional_and_links_both_pages(root):
    """줄마다 확정(FINAL.txt)/잠정, 검증 실패/통과, 수집 미완을 적고 두 화면을 잇는다.

    08:20 확정 모드가 전날을 확정치로 다시 만드는데, 목록은 어느 날이 확정인지 안 적었다 —
    잠정 리포트를 확정으로 읽어도 알 길이 없었다.
    """
    (root / "2026-11-05" / "FINAL.txt").write_text("[…] 확정치로 만들었다.", "utf-8")
    page = srv.index_html(str(root), today=date(2026, 11, 7))
    final, prov, inc = _row(page, "2026-11-05"), _row(page, "2026-11-06"), _row(page, "2026-11-07")
    assert ">확정<" in final and "잠정" not in final and "검증 실패" in final
    assert ">잠정<" in prov and ">확정<" not in prov and "검증 통과" in prov
    assert "수집 미완" in inc and "잠정" not in inc and "확정" not in inc, "리포트 없는 날에 확정/잠정을 붙였다"
    for d, row in (("2026-11-05", final), ("2026-11-06", prov)):
        assert f'href="/{d}/numbers.html"' in row and f'href="/{d}/viewer.html"' in row


def test_rebuilt_day_says_rebuilt_alongside_final(root, get):
    """지난 기준일을 지금 코드·확정 데이터로 다시 만든 날은 그날 저녁 게시본이 아니다 — 목록이 말하고 근거를 연다."""
    d = root / "2026-11-05"
    (d / "FINAL.txt").write_text("재구성", "utf-8")
    (d / "REBUILT.txt").write_text("2026-11-08 10:00 현재 코드·확정 데이터로 다시 만듦\nfinalize: verified\n", "utf-8")
    page = srv.index_html(str(root), today=date(2026, 11, 7))
    row, other = _row(page, "2026-11-05"), _row(page, "2026-11-06")
    assert ">확정<" in row and ">재구성<" in row and 'href="/2026-11-05/REBUILT.txt"' in row
    assert "재구성" not in other, "재구성 표시가 없는 날에 붙었다"
    status, h, body = get("/2026-11-05/REBUILT.txt")
    assert status == 200 and h["Content-Type"].startswith("text/plain") and "다시 만듦" in body.decode()


def test_old_rebuild_without_a_finalize_line_is_not_called_final(root):
    """옛 재구성(3617962, 09-02·09-28)은 FINAL.txt 가 있어도 finalize: 줄이 없다 — 확정을 확인한 기록이 없는 날이다."""
    d = root / "2026-11-05"
    (d / "FINAL.txt").write_text("재구성", "utf-8")
    (d / "REBUILT.txt").write_text("2026-11-08 17:52 현재 코드(3617962)·확정 데이터로 다시 만듦\n", "utf-8")
    row = _row(srv.index_html(str(root), today=date(2026, 11, 7)), "2026-11-05")
    assert ">확정 미확인<" in row and ">확정<" not in row and ">재구성<" in row


def test_digest_and_validation_docs_are_served_and_nothing_else_around_them(root, get):
    """비공개 웹의 허용 목록 — 다이제스트 글·카드와 문서 사본은 열리고, 곁의 다른 것은 안 열린다."""
    d = root / "2026-11-06"
    (d / "digest.md").write_text("글", "utf-8")
    (d / "digest.png").write_bytes(b"\x89PNG" + b"x" * 500)
    (d / "digest.json").write_text("{}", "utf-8")
    (d / "digest_card.html").write_text("<html>", "utf-8")
    (d / "validation").mkdir()
    (d / "validation" / "results.md").write_text("# 결과", "utf-8")
    (d / "validation" / "secret.txt").write_text("x", "utf-8")
    status, h, body = get("/2026-11-06/digest.md")
    assert status == 200 and h["Content-Type"].startswith("text/plain") and body.decode() == "글"
    status, h, body = get("/2026-11-06/digest.png", headers={"Accept-Encoding": "gzip"})
    assert status == 200 and h["Content-Type"] == "image/png" and body.startswith(b"\x89PNG")
    assert "Content-Encoding" not in h, "그림을 다시 압축하지 않는다"
    status, h, body = get("/2026-11-06/validation/results.md")
    assert status == 200 and h["Content-Type"].startswith("text/plain") and "결과" in body.decode()
    for path in ("/latest/digest.md", "/latest/digest.png", "/latest/validation/results.md"):
        status, h, _ = get(path)
        assert status == 302 and h["Location"] == path.replace("/latest", "/2026-11-06"), path
    for path in ("/2026-11-06/digest.json", "/2026-11-06/digest_card.html", "/2026-11-06/validation/secret.txt",
                 "/2026-11-06/validation/../payload.json", "/2026-11-06/validation/.md",
                 "/2026-11-06/other/results.md", "/2026-11-06/validation/a/b.md", "/latest/validation/secret.txt"):
        assert get(path)[0] == 404, path


def test_index_links_extras_only_when_the_folder_has_them(root):
    d = root / "2026-11-06"
    page = srv.index_html(str(root), today=date(2026, 11, 7))
    assert "/latest/trust.html" not in page and "/2026-11-06/digest.md" not in page
    for f in ("trust.html", "digest.md", "digest.png", "map.html", "map.png", "map_wide.png"):
        (d / f).write_text("x", "utf-8")
    page = srv.index_html(str(root), today=date(2026, 11, 7))
    assert 'href="/latest/map.html"' in page and 'href="/2026-11-06/map.html"' in page
    assert 'href="/latest/map.png"' in page and 'href="/2026-11-06/map_wide.png"' in page
    assert srv.FILES["map.png"] == srv.FILES["map_wide.png"] == "image/png"
    assert 'href="/latest/trust.html"' in page and 'href="/latest/digest.md"' in page and 'href="/latest/digest.png"' in page
    assert 'href="/2026-11-06/trust.html"' in page and 'href="/2026-11-05/trust.html"' not in page


def test_rebuilt_day_outside_the_finalize_window_is_neither_final_nor_provisional(root):
    """REBUILT.txt 의 finalize: unverified — 창 밖이라 확정 기록이 없다. '잠정'(값이 바뀔 수 있다)도 '확정' 도 아니다."""
    d = root / "2026-11-05"
    (d / "REBUILT.txt").write_text("… 다시 만듦; 원본은 x\ncommit: " + "f" * 40 + "\nfinalize: unverified\n", "utf-8")
    row = _row(srv.index_html(str(root), today=date(2026, 11, 7)), "2026-11-05")
    assert ">확정 기록 없음<" in row and ">재구성<" in row
    assert ">잠정<" not in row and ">확정<" not in row
    (d / "REBUILT.txt").write_text("…\nfinalize: pending\n", "utf-8")              # 창 안 — 아직 잠정
    assert ">잠정<" in _row(srv.index_html(str(root), today=date(2026, 11, 7)), "2026-11-05")
    assert srv.rebuilt_field(str(d / "REBUILT.txt"), "commit") is None             # 없는 줄
    assert srv.rebuilt_field(str(d / "없는 파일.txt"), "finalize") is None          # 못 읽는 파일


def test_the_newest_row_and_its_status_stand_out(root):
    page = srv.index_html(str(root), today=date(2026, 11, 7))
    assert _row(page, "2026-11-06").startswith('<li class="latest">')
    assert 'class="latest"' not in _row(page, "2026-11-05")
    hero = page[page.index('class="hero"'):page.index("</div>", page.index('class="hero"'))]
    assert "2026-11-06" in hero and "잠정" in hero and "검증 통과" in hero


def test_index_does_not_claim_reports_never_change(root):
    """08:20 확정 모드가 전날 리포트를 다시 만든다 — "만들어 둔 리포트는 안 바뀐다" 는 틀린 말이었다."""
    page = srv.index_html(str(root))
    assert "안 바뀐다" not in page
    assert "08:20" in page and "확정" in page


def test_index_fits_a_phone_without_a_wide_table(root):
    """390px 폰에서 가로 스크롤이 안 생긴다 — 고정 열 표 대신 줄바꿈되는 목록이다."""
    page = srv.index_html(str(root))
    assert 'name="viewport" content="width=device-width' in page
    assert "<table" not in page
    assert "ul.days li{display:flex;flex-wrap:wrap" in page, "목록 줄이 좁은 화면에서 안 접힌다"


def test_final_note_is_served_as_text(get, root):
    (root / "2026-11-06" / "FINAL.txt").write_text("확정", "utf-8")
    status, h, body = get("/2026-11-06/FINAL.txt")
    assert status == 200 and h["Content-Type"].startswith("text/plain") and body.decode() == "확정"

# ── serve.sh — 떠 있는데 대답이 없는 서버 ─────────────────────────────────────

#: 가짜 서버는 크론 서버와 같은 인자(--root·--host·--port·--pidfile)를 받는다 — :func:`_start_as_cron_server`.
HUNG = """
import os, socket, sys, time
arg = dict(zip(sys.argv[1::2], sys.argv[2::2]))
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(arg["--port"])))
s.listen(16)                       # 연결은 받아 두고(백로그) 대답은 영영 안 한다
open(arg["--pidfile"], "w").write(str(os.getpid()))
time.sleep(120)
"""


@pytest.fixture
def web(tmp_path):
    if not shutil.which("curl") or not shutil.which("flock"):
        pytest.skip("curl·flock 이 없다")
    r = tmp_path / "sector-flow"
    (r / "scripts").mkdir(parents=True)
    (r / "reports").mkdir()
    for name in ("serve.sh", "serve_reports.py"):
        shutil.copy(REPO / "scripts" / name, r / "scripts" / name)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    procs: list[subprocess.Popen] = []
    yield r, port, procs
    # 저마다 새 세션으로 띄웠다 — 프로세스 그룹째 끈다(변이가 pid 를 흐려도 서버가 남지 않게).
    for p in procs:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, sig)
            except ProcessLookupError:
                break
            try:
                p.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue


def _alert_stub(r: Path) -> tuple[Path, Path]:
    """가짜 alert.sh — 받은 (수준|제목)과 본문을 파일에 적는다. 진짜 채널로는 안 간다."""
    log = r / "alert.log"
    stub = r / "alert.sh"
    stub.write_text(f'#!/bin/sh\necho "$1|$2" >> "{log}"\ncat >> "{log}"\n')
    stub.chmod(0o755)
    return stub, log


def _serve_sh(r: Path, port: int, alert: Path | None = None) -> subprocess.Popen:
    env = {**os.environ, "SECTOR_FLOW_HOST": "127.0.0.1", "SECTOR_FLOW_PORT": str(port),
           "SECTOR_FLOW_ALERT": str(alert or r / "없는-alert.sh")}
    return subprocess.Popen(["/bin/bash", str(r / "scripts" / "serve.sh")], env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)


def _healthy(port: int) -> bool:
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        c.request("GET", "/healthz")
        return c.getresponse().status == 200
    except OSError:
        return False


def _until(cond, timeout: float = 30) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.2)
    return False


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_as_cron_server(r: Path, port: int, code: str, procs: list) -> subprocess.Popen:
    """가짜 서버를 크론 서버와 **같은 명령줄**로 띄운다 — serve.sh 는 명령줄이 자기가 띄우는 인자와 글자 그대로 같은
    프로세스만 끈다(#129). 가짜 코드를 잠깐 ``scripts/serve_reports.py`` 자리에 두고, 뜬 뒤(pid 를 적은 뒤) 진짜 사본으로 되돌린다."""
    script = r / "scripts" / "serve_reports.py"
    real = script.read_text("utf-8")
    pidfile = r / "reports" / ".serve.pid"
    pidfile.unlink(missing_ok=True)
    script.write_text(code, "utf-8")
    try:
        p = subprocess.Popen(["flock", str(r / "reports" / ".serve.lock"), sys.executable, str(script),
                              "--root", str(r / "reports"), "--host", "127.0.0.1", "--port", str(port),
                              "--pidfile", str(pidfile)], start_new_session=True)
        procs.append(p)
        assert _until(lambda: pidfile.exists() and pidfile.read_text().strip() != "", 10)
    finally:
        script.write_text(real, "utf-8")
    return p


def test_serve_sh_restarts_a_server_that_stops_answering(web):
    """프로세스만 살아 있고 대답이 없으면 잠금만 보는 크론은 며칠이고 0 이다 — 아무도 모른다."""
    r, port, procs = web
    pidfile = r / "reports" / ".serve.pid"
    hung = _start_as_cron_server(r, port, HUNG, procs)
    hung_pid = int(pidfile.read_text())

    stub, alert_log = _alert_stub(r)
    p = _serve_sh(r, port, stub)
    procs.append(p)
    assert _until(lambda: _healthy(port), 40), "멈춘 서버를 그대로 뒀다"
    assert hung.wait(timeout=10) is not None
    assert int(pidfile.read_text()) != hung_pid
    os.kill(int(pidfile.read_text()), signal.SIGTERM)
    out, _ = p.communicate(timeout=15)
    assert "대답하지 않는다" in out
    # 끈 서버의 크론 줄은 TERM 이면 0(알림 없음)·KILL 이면 137(이유 없는 꼬리)이다 — serve.sh 가 이유를 담아 한 번 알린다.
    alert = alert_log.read_text() if alert_log.exists() else ""
    assert alert.count("재시작") == 1, alert
    assert f"pid {hung_pid}" in alert and "대답하지 않는다" in alert and "curl" in alert, alert


def test_serve_sh_kills_the_hung_cron_server_not_a_hand_started_one(web):
    """같은 체크아웃에서 손으로 띄운 서버(기본값)가 있어도 serve.sh 는 멈춘 크론 서버를 끈다 — 명령줄에 serve_reports.py
    가 있는지만 보던 때는 .serve.pid 가 손 서버를 가리키면 손 서버를 끄고, 멈춘 크론 서버는 잠금을 쥔 채 남았다(#129)."""
    r, port, procs = web
    pidfile = r / "reports" / ".serve.pid"
    hung = _start_as_cron_server(r, port, HUNG, procs)
    hand_port = _free_port()
    hand = subprocess.Popen([sys.executable, str(r / "scripts" / "serve_reports.py"), "--port", str(hand_port)],
                            stdout=subprocess.DEVNULL, start_new_session=True)
    procs.append(hand)
    assert _until(lambda: _healthy(hand_port), 20)
    # 옛 코드의 손 서버나 --pidfile 을 준 손 실행이 pid 파일을 덮어쓴 자리 — serve.sh 는 그래도 크론 서버를 찾아야 한다.
    pidfile.write_text(str(hand.pid))

    p = _serve_sh(r, port)
    procs.append(p)
    assert _until(lambda: _healthy(port), 40), "멈춘 크론 서버를 끄고 다시 띄우지 못했다"
    assert hung.wait(timeout=10) is not None
    assert hand.poll() is None and _healthy(hand_port), "손으로 띄운 서버를 껐다"
    assert int(pidfile.read_text()) not in (hand.pid, 0)
    os.kill(int(pidfile.read_text()), signal.SIGTERM)
    p.communicate(timeout=15)


def test_only_the_server_given_a_pidfile_writes_it_and_clears_the_misses(tmp_path):
    """손으로 띄운 서버(인자 없음)는 .serve.pid·.serve.misses 를 안 바꾼다 — 바꾸면 serve.sh 가 멈춘 크론 서버 대신 손
    서버를 노리고, 크론의 기동 실패 횟수가 지워진다(#129). serve.sh 가 --pidfile 을 준 서버만 둘을 만진다."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "reports").mkdir()
    shutil.copy(REPO / "scripts" / "serve_reports.py", repo / "scripts" / "serve_reports.py")
    misses, pidfile = repo / "reports" / ".serve.misses", repo / "reports" / ".serve.pid"
    misses.write_text("5")

    def run(*extra: str) -> int:
        p = subprocess.Popen([sys.executable, str(repo / "scripts" / "serve_reports.py"), "--port", "0", *extra],
                             stdout=subprocess.PIPE, text=True)
        try:
            assert "http://" in p.stdout.readline()  # 떴다는 줄 — pid·횟수는 그 앞에서 정리된다
        finally:
            p.send_signal(signal.SIGTERM)
            p.wait(timeout=10)
        return p.pid

    run()
    assert not pidfile.exists() and misses.read_text() == "5", "손으로 띄운 서버가 크론의 pid·기동 실패 횟수를 바꿨다"
    pid = run("--pidfile", str(pidfile))
    assert pidfile.read_text() == str(pid) and not misses.exists()


def test_main_touches_the_pid_and_misses_files_only_with_a_pidfile(tmp_path, monkeypatch):
    """위 검사의 같은 규칙을 이 프로세스 안에서 — 서버를 돌리지 않고 묶은 뒤 바로 돌아오게 한다(변경 줄 커버리지가
    임시 사본으로 띄운 서버는 못 센다)."""
    monkeypatch.setattr(srv.ThreadingHTTPServer, "serve_forever", lambda self, *a, **k: None)
    monkeypatch.setattr(srv.signal, "signal", lambda *a: None)
    monkeypatch.setattr(srv.Handler, "root", getattr(srv.Handler, "root", ""))   # main 이 바꾼다 — 끝나면 되돌린다
    misses, pidfile = tmp_path / ".serve.misses", tmp_path / "cron.pid"
    misses.write_text("5")
    args = ["--root", str(tmp_path), "--host", "127.0.0.1", "--port", "0"]
    assert srv.main(args) == 0
    assert not pidfile.exists() and not (tmp_path / ".serve.pid").exists() and misses.read_text() == "5"
    assert srv.main([*args, "--pidfile", str(pidfile)]) == 0
    assert pidfile.read_text() == str(os.getpid()) and not misses.exists()


UNHEALTHY = """
import http.server, os, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = b"unhealthy - FileNotFoundError: reports gone\\n"
        self.send_response(503)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def log_message(self, *a):
        pass
arg = dict(zip(sys.argv[1::2], sys.argv[2::2]))
s = http.server.HTTPServer(("127.0.0.1", int(arg["--port"])), H)
open(arg["--pidfile"], "w").write(str(os.getpid()))
s.serve_forever()
"""


def _start_unhealthy(r: Path, port: int, procs: list) -> int:
    _start_as_cron_server(r, port, UNHEALTHY, procs)
    assert _until(lambda: _status(port) == 503, 10)
    return int((r / "reports" / ".serve.pid").read_text())


def _status(port: int) -> int | None:
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
        c.request("GET", "/healthz")
        return c.getresponse().status
    except OSError:
        return None


def test_serve_sh_names_a_503_and_resets_the_streak_once_healthy(web):
    """503(리포트를 못 보여 준다)은 무응답과 다른 일이다 — 알림이 그 이유(본문)를 싣는다. 건강해지면 연속 횟수를 지운다."""
    r, port, procs = web
    sick_pid = _start_unhealthy(r, port, procs)
    stub, alert_log = _alert_stub(r)
    p = _serve_sh(r, port, stub)
    procs.append(p)
    assert _until(lambda: _healthy(port), 40)
    alert = alert_log.read_text()
    assert f"pid {sick_pid}" in alert and "HTTP 503" in alert and "reports gone" in alert, alert
    assert "대답하지 않는다" not in alert, "503 을 무응답이라 불렀다"
    assert (r / "reports" / ".serve.restarts").read_text().strip() == "1"
    again = subprocess.run(["/bin/bash", str(r / "scripts" / "serve.sh")], capture_output=True, text=True,
                           timeout=30, env={**os.environ, "SECTOR_FLOW_HOST": "127.0.0.1",
                                            "SECTOR_FLOW_PORT": str(port), "SECTOR_FLOW_ALERT": str(stub)})
    assert again.returncode == 0 and not (r / "reports" / ".serve.restarts").exists()


@pytest.mark.parametrize(("before", "alerts"), [(1, False), (11, True)])
def test_serve_sh_restart_alerts_once_an_hour_not_every_five_minutes(web, before, alerts):
    """다시 띄워도 503 이 이어지면 5분마다 재시작한다 — 알림까지 5분마다면 하루 288건이다(연속 첫 회와 12회마다)."""
    r, port, procs = web
    _start_unhealthy(r, port, procs)
    (r / "reports" / ".serve.restarts").write_text(str(before))
    stub, alert_log = _alert_stub(r)
    p = _serve_sh(r, port, stub)
    procs.append(p)
    assert _until(lambda: _healthy(port), 40)
    assert (r / "reports" / ".serve.restarts").read_text().strip() == str(before + 1)
    assert alert_log.exists() == alerts, alert_log.read_text() if alert_log.exists() else ""
    if alerts:
        assert f"연속 {before + 1}회" in alert_log.read_text()


def test_serve_sh_leaves_a_healthy_server_alone(web):
    """대답하는 서버를 5분마다 죽였다 살리면 그 틈의 요청이 끊긴다."""
    r, port, procs = web
    stub, alert_log = _alert_stub(r)
    first = _serve_sh(r, port, stub)
    procs.append(first)
    assert _until(lambda: _healthy(port), 20)
    pid = (r / "reports" / ".serve.pid").read_text()
    again = subprocess.run(["/bin/bash", str(r / "scripts" / "serve.sh")], capture_output=True, text=True,
                           timeout=30, env={**os.environ, "SECTOR_FLOW_HOST": "127.0.0.1",
                                            "SECTOR_FLOW_PORT": str(port), "SECTOR_FLOW_ALERT": str(stub)})
    assert again.returncode == 0, again.stdout + again.stderr
    assert not alert_log.exists(), "건강한 서버에 재시작 알림을 보냈다"
    assert first.poll() is None and (r / "reports" / ".serve.pid").read_text() == pid
    assert _healthy(port)
