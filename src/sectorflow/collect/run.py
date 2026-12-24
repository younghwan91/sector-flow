"""``sector-flow-collect`` — 자기 증권사 키로 sqlite 를 채운다. 서브커맨드 ``smoke`` · ``universe`` · ``backfill`` · ``daily`` · ``sectors`` · ``reseed`` · ``dart-shares``.

    sector-flow-collect smoke --code 005930
    sector-flow-collect universe --db data/byo.db                # 코스피·코스닥 전 종목·업종(ka10099, 호출 2 + 쪽)
    sector-flow-collect backfill --db data/byo.db --sectors "운송/창고,오락/문화" --days 300
    sector-flow-collect backfill --db data/byo.db --map-only     # 지도 전용: TR 2개, 기본 120거래일
    sector-flow-collect daily --db data/byo.db --map-only        # 마지막 저장일부터 오늘까지(지도 전용: TR 2개)
    sector-flow-collect dart-shares --db data/byo.db          # 선택: DART 분기 주식수(본인 DART_API_KEY)
    sector-flow-collect sectors --db data/byo.db --csv my_sectors.csv   # 선택: 자기 섹터 표(code,sector)
    sector-flow-collect --busy-file deploy/kiwoom_busy.simnode.toml backfill ... --resume

같은 앱키를 다른 프로그램과 나눠 쓰면 ``--busy-file`` 로 그 프로그램의 운영 창을 준다(:mod:`.busy`). 요청 직전마다
창을 확인하고, 창에 들어서면 그 요청을 보내지 않고 멈춘다(종료코드 75). 끝난 종목은 커밋돼 있어 ``--resume`` 이 이어 받는다.

``daily`` 는 백필한 종목(과 같은 섹터의 신규 상장)을 종목마다 자기 마지막 저장일부터 오늘까지 받는다. 끝날은 KRX 휴장
달력 정본(``scripts/krx_calendar.py``)이 정하고, 애프터마켓이 끝난 20:00 KST 전이면 오늘은 받지 않는다. 마지막
저장일은 다시 받아 덮는다 — 그날 잠정치가 다음 실행에서 새 값이 된다.

증권사는 ``--broker``(:mod:`.brokers`, 기본 키움). 섹터는 증권사와 떼어 한 벌로 둔다(``stocks.sector_source``) — 키움 업종명,
그 증권사의 업종, 또는 ``sectors --csv`` 의 자기 표. 섹터를 안 주는 증권사로 목록을 받아도 저장된 섹터는 지워지지 않는다.
"""

from __future__ import annotations

import argparse
import csv
import io
import functools
import importlib.util
import json
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any

from . import dart, fetch, write
from .auth import MissingKeys, load_dart_key, mask
from . import busy
from .brokers import BROKERS, DEFAULT as DEFAULT_BROKER, Broker, Settings, venue_of
from .brokers import kiwoom as kiwoom_broker
from .brokers.base import sd_tuple
from .brokers.http import BrokerAuthError
from .kiwoom import BusyWindow, CallBudgetExceeded, KiwoomRest, TokenConflict
from .shares import reseed
from sectorflow.report_cli import script_path
from sectorflow.settings import CollectSettings

if TYPE_CHECKING:
    import sqlite3
    from collections.abc import Callable
    from types import ModuleType

KST = timezone(timedelta(hours=9))
#: 운영 창에 걸려 멈췄다 — 다시 돌리면 된다(daily_report.sh 의 "수집 미완" 과 같은 값).
EXIT_BUSY = 75
#: 실패율이 이걸 넘으면 실행 실패(quant-airflow ``combined.py:210`` 과 같다).
MAX_FAIL_RATE = 0.20
#: 종목 하나가 아니라 실행 전체의 문제라 종목 고리가 롤백 뒤 다시 던지는 예외. 키·토큰 실패(``BrokerAuthError``)를 종목 실패로
#: 적고 넘어가면 다음 종목이 토큰을 다시 요청한다 — 키가 틀리면 종목 수만큼 발급 요청이 나간다(이슈 #124).
STOP_RUN: tuple[type[Exception], ...] = (CallBudgetExceeded, TokenConflict, BusyWindow, BrokerAuthError)


class FlowTruncated(RuntimeError):
    """수급이 쪽 상한에서 잘렸다 — 그 종목은 저장·완료 표시 없이 실패로 센다(다음 실행이 다시 받는다).

    받은 쪽만 저장하고 완료로 표시하면 ``backfill --resume`` 이 건너뛰고, ``daily`` 는 마지막 저장일이 끝날이라
    더는 받지 않아 빠진 구간이 영구히 빈다. 종목 목록이 잘리면 아무것도 쓰지 않는 것과 같은 원칙이다.
    """


#: 지도 전용 수집이 부르는 TR — 종목·업종 목록과 수급뿐(설계 §5). ``daily --map-only`` 와 ``backfill --map-only`` 가
#: 같이 쓴다. 클라이언트가 이 밖의 TR 을 요청 전에 막는다(``_client(args, only=map_only_trs)``).
map_only_trs = ("ka10099", "ka10059")
#: ``backfill --days`` 기본값 — 전체 수집 300거래일, 지도 전용 120거래일(설계 §9: 빠른 길을 기본으로).
BACKFILL_DAYS = 300
MAP_ONLY_DAYS = 120
#: 그날 수급·통합 종가가 다 찬 시각(KST 시) — 애프터마켓(16:00~20:00)이 끝난 뒤. 그 전이면 오늘은 받지 않는다.
DAY_DONE_HOUR_KST = 20


def _settings(args: argparse.Namespace, windows: list[busy.Window]) -> Settings:
    """CLI 인자와 운영 창 → 어댑터 설정. 긴 대기 알림은 표준 오류로 찍는다.

    Args:
        args: 파싱한 CLI 인자(``env_file``·``rate``·``max_calls``, 선택 ``i_understand_ls_terms``).
        windows: 운영 창 목록(:func:`busy.load`).

    Returns:
        어댑터 설정.
    """
    accepted = frozenset({"ls"} if getattr(args, "i_understand_ls_terms", False) else ())
    return Settings(env_file=args.env_file, rate=args.rate, max_calls=args.max_calls,
                    guard=busy.make_guard(windows), notice=lambda m: print(m, file=sys.stderr), accepted_terms=accepted)


def _client(args: argparse.Namespace, only: "tuple[str, ...] | None" = None) -> KiwoomRest:
    """키움 세션 — 전체 수집(일봉·주식수·업종지수)과 키움 어댑터가 같이 쓴다. 테스트가 이 자리에 가짜 전송을 끼운다.

    Args:
        args: 파싱한 CLI 인자(``busy_file`` 등).
        only: 주면 이 TR 만 부른다.

    Returns:
        키움 세션. 운영 창 설정이 없으면 표준 오류에 경고를 찍는다.
    """
    windows = busy.load(args.busy_file)
    if not windows:
        print(busy.SHARED_KEY_WARNING, file=sys.stderr)
    return kiwoom_broker.rest(_settings(args, windows), only=only)


def _broker(args: argparse.Namespace, only: "tuple[str, ...] | None" = None) -> Broker:
    """``--broker`` 의 어댑터. 키움은 :func:`_client` 세션을 감싼다(``only`` 는 키움 TR 제한).

    Args:
        args: 파싱한 CLI 인자. ``broker`` 가 없으면 기본 증권사.
        only: 키움 TR 제한(키움 밖 증권사에는 쓰지 않는다).

    Returns:
        증권사 어댑터.
    """
    name = getattr(args, "broker", DEFAULT_BROKER)
    if name == "kiwoom":
        return kiwoom_broker.KiwoomBroker(_client(args, only=only) if only else _client(args))
    return BROKERS[name](_settings(args, busy.load(args.busy_file)))


@functools.lru_cache(maxsize=1)
def krx_calendar() -> ModuleType:
    """KRX 휴장 달력 정본 ``scripts/krx_calendar.py`` — 설치본은 wheel 사본(:func:`sectorflow.report_cli.script_path`).

    Returns:
        불러온 달력 모듈(한 번만 불러 캐시한다).
    """
    path = script_path("krx_calendar.py")
    spec = importlib.util.spec_from_file_location("sectorflow_krx_calendar", path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _now_kst() -> datetime:
    """KST 현재 시각(시험이 바꿔 끼운다).

    Returns:
        시간대가 KST 인 현재 시각.
    """
    return datetime.now(KST)


def target_day(now: datetime) -> str:
    """증분의 끝날(YYYY-MM-DD) — ``now`` 이하 마지막 거래일. 오늘이 거래일이라도 20시 전이면 앞 거래일이다.

    Args:
        now: 기준 시각(KST 로 바꿔 본다).

    Returns:
        ISO 날짜 문자열.

    Raises:
        SystemExit: 오늘의 해나 앞 거래일이 KRX 달력 밖일 때.
    """
    cal = krx_calendar()
    now = now.astimezone(KST)
    today = now.date()
    known = cal.is_trading_day(today)
    if known is None:
        raise SystemExit(f"{today.year}년이 KRX 달력(scripts/krx_calendar.py)에 없다 — 거래일을 못 가른다")
    if known and now.hour >= DAY_DONE_HOUR_KST:
        return today.isoformat()
    prev = cal.prev_trading_day(today)
    if prev is None:
        raise SystemExit(f"{today} 앞 거래일이 KRX 달력(scripts/krx_calendar.py) 밖이다")
    return prev


def window_start(end: str, days: int) -> str:
    """``end`` 에서 끝나는 ``days`` 거래일 창의 첫날(YYYY-MM-DD) — KRX 휴장 달력 정본으로 센다.

    달력 밖 해의 평일은 거래일인지 모른다 — 창에 든 그런 평일의 1/12 + 4일(휴장은 한 해 평일의 약 1/16, 명절 연휴가 뭉친 몫을 더해)을
    앞으로 더 넓혀 모자라지 않게 한다.
    지도 전용 백필은 업종지수(ka20006)를 부르지 않으니 001 일봉 대신 이 달력이 하한을 정한다.

    Args:
        end: 창의 끝날(ISO 문자열).
        days: 창 길이(거래일).

    Returns:
        창 첫날(ISO 문자열).
    """
    span = days * 2 + 14
    while True:
        start = (datetime.fromisoformat(end) - timedelta(days=span)).date()
        found, unknown = krx_calendar().trading_days(start, end)
        cal = sorted(found + unknown)
        if len(cal) >= days:
            unsure = sum(d >= cal[-days] for d in unknown)
            need = days + (unsure // 12 + 4 if unsure else 0)
            if len(cal) >= need:
                return cal[-need]
        span *= 2


def _gap_days(since: str, end: str) -> int:
    """(since, end] 의 거래일 수 — 달력 밖 평일은 거래일로 친다(쪽 수를 넉넉히).

    Args:
        since: 구간 앞 끝(ISO 문자열, 미포함).
        end: 구간 뒤 끝(ISO 문자열, 포함).

    Returns:
        거래일 수(달력 밖 평일 포함).
    """
    start = (datetime.fromisoformat(since) + timedelta(days=1)).date()
    days, unknown = krx_calendar().trading_days(start, end)
    return len(days) + len(unknown)


def stored_listing(con: sqlite3.Connection, name: str) -> list[dict[str, Any]]:
    """전 종목 목록 API 가 없는 증권사(:attr:`Broker.lists_stocks` 거짓)의 목록 — 저장된 ``stocks``. 비었으면 갈 길을 적고 멈춘다.

    Args:
        con: BYO sqlite 연결.
        name: 증권사 이름(메시지용).

    Returns:
        ``code``·``name``·``market``·``sector``·``kind``·``sector_source`` 사전 목록(코드순).

    Raises:
        SystemExit: ``stocks`` 가 비었을 때.
    """
    rows = [dict(zip(("code", "name", "market", "sector", "kind", "sector_source"), r)) for r in con.execute(
        "SELECT code, name, market, COALESCE(sector, ''), COALESCE(kind, ''), sector_source FROM stocks ORDER BY code")]
    if not rows:
        raise SystemExit(f"⏹ --broker {name} 는 전 종목 목록 API 가 없다 — 먼저 종목 목록을 넣는다: 키움 키로 "
                         "universe --broker kiwoom, 또는 sectors --csv <표> --add-missing(docs/byo/brokers.md)")
    return rows


def listing(broker: Broker, con: sqlite3.Connection) -> list[dict[str, Any]]:
    """증권사 목록(없으면 저장된 ``stocks``) — 섹터는 저장된 한 벌을 따른다(:func:`write.with_stored_sectors`).

    Args:
        broker: 증권사 어댑터.
        con: BYO sqlite 연결.

    Returns:
        섹터·출처를 고친 종목 목록 행.

    Raises:
        SystemExit: 목록 API 가 없는 증권사인데 ``stocks`` 가 비었을 때.
    """
    rows = broker.universe() if broker.lists_stocks else stored_listing(con, broker.name)
    return write.with_stored_sectors(con, rows)


def guard_venue(con: sqlite3.Connection, broker: Broker) -> None:
    """이 sqlite 에 거래소 기준이 다른 수급이 있으면 멈춘다 — KRX 단독(키움·한국투자·LS…)과 KRX+NXT 통합(토스)은 같은 날 숫자가
    달라 한 지도에 더하면 뜻이 없다. 섞으려면 다른 ``--db`` 를 쓴다.

    Args:
        con: BYO sqlite 연결. 멈출 때는 닫는다.
        broker: 이번 실행의 증권사 어댑터.

    Raises:
        SystemExit: 거래소 기준이 다른 출처의 수급이 있을 때.
    """
    have = {r[0] for r in con.execute("SELECT DISTINCT source FROM supply_demand").fetchall()}
    bad = sorted(s for s in have if s != broker.name and venue_of(s) != broker.capability.venue)
    if bad:
        con.close()
        raise SystemExit(f"⏹ 이 sqlite 에는 거래소 기준이 다른 수급이 있다({', '.join(f'{s}={venue_of(s)}' for s in bad)}) — "
                         f"--broker {broker.name} 는 {broker.capability.venue} 다. 섞지 않는다: 다른 --db 를 준다")


def _require_map_only(args: argparse.Namespace, map_only: bool) -> None:
    """키움 밖의 증권사는 지도 전용 수집만 한다 — 일봉·주식수·업종지수 TR 이 어댑터에 없다.

    Args:
        args: 파싱한 CLI 인자(``broker``).
        map_only: ``--map-only`` 를 줬나.

    Raises:
        SystemExit: 키움 밖 증권사인데 지도 전용이 아닐 때.
    """
    name = getattr(args, "broker", DEFAULT_BROKER)
    if name != "kiwoom" and not map_only:
        raise SystemExit(f"⏹ --broker {name} 는 지도 전용 수집만 한다(수급·종목 목록) — --map-only 를 준다")


def collect_flows(broker: Broker, con: sqlite3.Connection, code: str, start: str, end: str, *,
                  days: int) -> "tuple[int, str, dict[str, Any]]":
    """종목 하나의 ``start``~``end``(YYYY-MM-DD, ``days`` 거래일) 수급 → ``supply_demand``. ``(행 수, 첫 날짜, 쪽 정보)``.

    지도 전용 수집의 종목 하나 — ``backfill``·``daily`` 가 같이 쓴다. 0행이면 :class:`fetch.EmptyResponse`.

    Args:
        broker: 증권사 어댑터.
        con: BYO sqlite 연결(커밋하지 않는다).
        code: 종목코드.
        start: 첫날(ISO 문자열).
        end: 끝날(ISO 문자열).
        days: 구간 거래일 수(어댑터가 쪽 수를 정하는 데 쓴다).

    Returns:
        ``(쓴 행 수, 받은 가장 이른 날짜 ISO 문자열, 쪽 정보 {"pages", "more", ...})``.

    Raises:
        fetch.EmptyResponse: 수급이 0행일 때.
    """
    info: dict = {}
    sd = [sd_tuple(r) for r in broker.investor_daily(code, start, end, days=days, info=info)]
    if not sd:
        raise fetch.EmptyResponse(f"{broker.name} 수급 0행")
    return write.upsert_supply_demand(con, sd), min(r[1] for r in sd), info


def _collect_prices(api: KiwoomRest, con: sqlite3.Connection, code: str, anchor: str, *, oldest: str, snap: str,
                    no_raw: bool, add: Callable[[str, int], None], failed: list[list[str]]) -> None:
    """수정·무수정 일봉(ka10081) · 기업행동 · 주식수(ka10001) — 지도 전용 수집에는 없는 나머지.

    Args:
        api: 키움 세션.
        con: BYO sqlite 연결(커밋하지 않는다).
        code: 종목코드.
        anchor: 기준일(``YYYYMMDD``). 여기서 과거로 받는다.
        oldest: 이 날(``YYYYMMDD``)보다 이른 일봉은 버린다.
        snap: 현재 주식수 행의 날짜(ISO 문자열).
        no_raw: 무수정 일봉을 건너뛸지.
        add: ``(표 이름, 행 수)`` 를 실행 합계에 더하는 함수.
        failed: ``[code, tr, 이유]`` 를 더할 실패 목록(주식수 없음).

    Raises:
        fetch.EmptyResponse: 수정주가 일봉이 0행일 때.
    """
    adj_rows = fetch.daily_chart(api, code, anchor, adjusted=True)
    bars = fetch.bar_records(code, adj_rows, oldest=oldest)
    if not bars:
        raise fetch.EmptyResponse("ka10081 수정 0행")
    add("daily_bars", write.upsert_bars(con, bars))
    add("daily_bars_adjusted", write.upsert_adjusted(con, bars))
    events = fetch.event_records(code, adj_rows)
    span = [str(r["dt"]) for r in adj_rows if r.get("dt")]
    if not no_raw:
        raw_rows = fetch.daily_chart(api, code, anchor, adjusted=False)
        add("daily_bars_raw", write.upsert_raw(con, fetch.bar_records(code, raw_rows, oldest=oldest)))
        events += fetch.event_records(code, raw_rows)
        span += [str(r["dt"]) for r in raw_rows if r.get("dt")]
    # 수정·무수정 응답이 같은 이벤트를 둘 다 싣는다 — 날짜로 하나만 남긴다(두 번 세면 시드가 두 배로 틀린다).
    events = list({(r[0], r[1]): r for r in events}.values())
    # 응답이 덮은 날짜 범위만 바꾼다 — 그 밖의 이벤트(이전 실행분)는 지우지 않는다.
    add("corporate_actions", write.replace_events(con, code, events, fetch.iso(min(span)), fetch.iso(max(span))))
    cur = fetch.listed_shares(api, code)
    if cur is None:
        failed.append([code, "ka10001", "상장주식수 없음"])
    else:
        add("shares_outstanding_history", write.upsert_shares(con, [(code, snap, cur)], "kiwoom"))
        add("shares_outstanding_history", reseed(con, [code]))


def _collect_indexes(api: KiwoomRest, con: sqlite3.Connection, sectors: set[str], anchor: str, *, oldest: str,
                     add: Callable[[str, int], None], failed: list[list[str]],
                     names: "dict[str, str] | None" = None, cal_rows: "list[dict] | None" = None) -> None:
    """업종지수: 종합 2개 + 고른 섹터와 이름이 같은 업종 코드 전부(index_returns 가 이름으로 묶는다).

    Args:
        api: 키움 세션.
        con: BYO sqlite 연결(커밋하지 않는다).
        sectors: 고른 섹터 이름.
        anchor: 기준일(``YYYYMMDD``).
        oldest: 이 날(``YYYYMMDD``)보다 이른 일봉은 버린다.
        add: ``(표 이름, 행 수)`` 를 실행 합계에 더하는 함수.
        failed: 0행인 업종을 ``[code, "ka20006", "0행"]`` 으로 더할 목록.
        names: 업종 코드 → 이름. ``None`` 이면 ka20003 으로 받는다.
        cal_rows: 이미 받은 001 일봉(있으면 다시 부르지 않는다).
    """
    if names is None:
        names = {i["code"]: i["name"] for i in fetch.industry_list(api)}
    want = {"001", "101"} | {c for c, n in names.items() if n in sectors}
    for code in sorted(want):
        r = cal_rows if code == "001" and cal_rows is not None else fetch.industry_daily(api, code, anchor)
        recs = fetch.index_records(code, names.get(code, ""), r, oldest=oldest)
        if not recs:
            failed.append([code, "ka20006", "0행"])
        add("sector_index", write.upsert_index(con, recs))


def _today() -> str:
    """KST 오늘.

    Returns:
        ``YYYYMMDD`` 문자열.
    """
    return datetime.now(KST).strftime("%Y%m%d")


def cmd_universe(args: argparse.Namespace) -> int:
    """전 시장 종목·업종 목록 → ``stocks``. 키움은 시장마다 1회 + 연속조회 쪽(토큰 1).

    Args:
        args: 파싱한 CLI 인자(``db``·``broker`` 등).

    Returns:
        종료코드 — 성공 0, 실패 1, 운영 창으로 멈춤 :data:`EXIT_BUSY`.

    Raises:
        SystemExit: 전 종목 목록 API 가 없는 증권사일 때.
    """
    broker = _broker(args)
    if not broker.lists_stocks:
        raise SystemExit(f"⏹ --broker {broker.name} 는 전 종목 목록 API 가 없다 — 키움 키로 universe --broker kiwoom 을 받거나 "
                         "sectors --csv <표> --add-missing 으로 넣는다(docs/byo/brokers.md)")
    con = write.open_db(args.db)
    run_id = write.start_run(con, "universe")
    rows: dict = {}
    failed: list = []
    notes: list = []
    ok = False
    interrupted = ""
    try:
        stocks = write.with_stored_sectors(con, broker.universe())
        rows["stocks"] = write.upsert_stocks(con, stocks)
        con.commit()
        ok = True
        by_market = Counter(s["market"] for s in stocks)
        no_sector = [s["code"] for s in stocks if not s["sector"]]
        if no_sector:
            notes.append(["-", broker.list_label, f"업종 없음 {len(no_sector)}종목(앞 5: {','.join(no_sector[:5])})"])
        print(f"🧺 {' · '.join(f'{m} {n}' for m, n in sorted(by_market.items()))}종목, "
              f"업종 {len({s['sector'] for s in stocks if s['sector']})}개")
    except (fetch.EmptyResponse, fetch.TruncatedResponse) as e:
        con.rollback()
        failed.append(["-", broker.list_label, str(e)])
        print(f"⏹ {e}", file=sys.stderr)
    except BusyWindow as e:
        con.rollback()
        interrupted = str(e)
        notes.append(["-", "busy", interrupted])
        print(f"⏸ {interrupted}", file=sys.stderr)
    finally:
        write.finish_run(con, run_id, calls=dict(broker.calls), rows=rows, failed=failed, ok=ok, notes=notes)
        con.close()
        print(json.dumps({"ok": ok, "interrupted": bool(interrupted), "calls": dict(broker.calls), "rows": rows,
                          "failed": failed, "notes": notes}, ensure_ascii=False, indent=1))
    if interrupted:
        return EXIT_BUSY
    return 0 if ok else 1


def cmd_smoke(args: argparse.Namespace) -> int:
    """TR 6개를 한 번씩 — 응답의 **모양**만 찍는다(값·토큰 없음).

    Args:
        args: 파싱한 CLI 인자(``code`` 등).

    Returns:
        종료코드 — 모든 TR 이 응답하면 0, 하나라도 오류면 1.

    Raises:
        BusyWindow: 운영 창 안일 때(그대로 올린다).
        TokenConflict: 토큰이 계속 무효일 때(그대로 올린다).
        CallBudgetExceeded: 호출 상한에 닿았을 때(그대로 올린다).
    """
    api = _client(args)
    anchor, code = _today(), args.code
    out: dict = {}

    def probe(name: str, fn: Callable[[], tuple[dict, dict[str, str]]]) -> None:
        """TR 하나를 불러 모양·날짜 범위를 ``out[name]`` 에 적는다. 그 밖의 오류는 가려서 적고 넘어간다.

        Args:
            name: TR 이름(결과 키).
            fn: ``(본문, 응답 헤더)`` 를 돌려주는 호출.

        Raises:
            BusyWindow: 운영 창 안일 때.
            TokenConflict: 토큰이 계속 무효일 때.
            CallBudgetExceeded: 호출 상한에 닿았을 때.
        """
        try:
            data, rh = fn()
            out[name] = {"shape": fetch.shape(data), "cont-yn": rh.get("cont-yn"),
                         "has_next_key": bool(rh.get("next-key"))}
            for k in (fetch.SD_KEY, fetch.CHART_KEY, fetch.INDEX_CHART_KEY, "list", fetch.INDEX_LIST_KEY):
                rows = data.get(k)
                if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "dt" in rows[0]:
                    ds = [str(r.get("dt", "")) for r in rows if r.get("dt")]
                    out[name]["dt_range"] = [min(ds), max(ds)]
                    out[name]["upd_stkpc_tp_values"] = sorted({str(r.get("upd_stkpc_tp", ""))
                                                               for r in rows})[:10]
        except (BusyWindow, TokenConflict, CallBudgetExceeded):
            raise
        except Exception as e:  # noqa: BLE001 — 한 TR 이 죽어도 나머지 모양은 본다
            out[name] = {"error": mask(f"{type(e).__name__}: {e}")[:300]}

    probe("ka10099", lambda: api.request("ka10099", {"mrkt_tp": "0"}))
    probe("ka10059", lambda: api.request("ka10059", {"dt": anchor, "stk_cd": code, "amt_qty_tp": "2",
                                                     "trde_tp": "0", "unit_tp": "1"}))
    probe("ka10081", lambda: api.request("ka10081", {"stk_cd": code, "base_dt": anchor, "upd_stkpc_tp": "1"}))
    probe("ka10001", lambda: api.request("ka10001", {"stk_cd": code}))
    probe("ka20003", lambda: api.request("ka20003", {"inds_cd": "001"}))
    probe("ka20006", lambda: api.request("ka20006", {"inds_cd": "001", "base_dt": anchor}))
    out["_calls"] = dict(api.calls)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not any("error" in v for k, v in out.items() if not k.startswith("_")) else 1


def cmd_backfill(args: argparse.Namespace) -> int:
    """조각 백필. ``--map-only`` 면 종목 목록·수급(:data:`map_only_trs`)만 — 하한은 KRX 달력, 끝날은 :func:`target_day`.

    Args:
        args: 파싱한 CLI 인자(``db``·``days``·``sectors``·``codes``·``limit``·``resume``·``map_only``·``no_raw`` 등).
            ``days`` 가 ``None`` 이면 여기서 기본값으로 채운다.

    Returns:
        종료코드 — 실패율이 :data:`MAX_FAIL_RATE` 이하면 0, 넘으면 1, 운영 창으로 멈춤 :data:`EXIT_BUSY`.

    Raises:
        SystemExit: 증권사·거래소 기준이 맞지 않거나, 001 일봉이 ``days`` 를 덮지 못하거나, 고른 종목이 없을 때.
        CallBudgetExceeded: 호출 상한에 닿았을 때(끝낸 종목은 커밋돼 있다).
        TokenConflict: 토큰이 계속 무효일 때.
        BrokerAuthError: 증권사 토큰을 받지 못했거나 다시 받은 토큰도 거절됐을 때(끝낸 종목은 커밋돼 있다).
    """
    map_only = args.map_only
    _require_map_only(args, map_only)
    if args.days is None:
        args.days = MAP_ONLY_DAYS if map_only else BACKFILL_DAYS
    broker = _broker(args, only=map_only_trs if map_only else None)
    con = write.open_db(args.db)
    guard_venue(con, broker)
    run_id = write.start_run(con, "backfill-map" if map_only else "backfill")
    # 끝날은 늘 마감된 거래일이다 — 장중(20시 전)에 받은 오늘 값은 잠정인데 끝난 날로 적혀 그날 저녁에도 다시 받지 않는다.
    asof = target_day(_now_kst())
    anchor = asof.replace("-", "")
    rows: dict = {}
    failed: list = []
    notes: list = []

    def add(table: str, n: int) -> None:
        """표별 쓴 행 수를 실행 합계에 더한다.

        Args:
            table: 표 이름.
            n: 쓴 행 수.
        """
        rows[table] = rows.get(table, 0) + n

    ok = False
    interrupted = ""
    try:
        # 1) 업종 목록과 거래일 달력(코스피 종합 001 일봉) — 백필 하한(oldest)을 정한다.
        #    지도 전용은 KRX 휴장 달력 정본으로 — 업종 TR 을 부르지 않는다.
        if map_only:
            oldest = window_start(asof, args.days).replace("-", "")
        else:
            rest = broker.api
            inds = fetch.industry_list(rest)
            names = {i["code"]: i["name"] for i in inds}
            cal_rows = fetch.industry_daily(rest, "001", anchor)
            cal = sorted({str(r["dt"]) for r in cal_rows if r.get("dt") and str(r["dt"]) <= anchor})
            if len(cal) < args.days:
                raise SystemExit(f"001 일봉이 {len(cal)}개뿐이다 — --days {args.days} 를 덮지 못한다")
            oldest = cal[-args.days]
            asof = fetch.iso(cal[-1])
        print(f"📅 {fetch.iso(oldest)} ~ {asof} ({args.days}거래일){' · 지도 전용' if map_only else ''}")

        # 2) 종목 마스터 → 조각
        # 섹터는 저장된 한 벌을 따른다(사용자 표·다른 키로 받은 업종) — 조각(--sectors)도 그 섹터로 고른다.
        stocks = listing(broker, con)
        sectors = {s.strip() for s in (args.sectors or "").split(",") if s.strip()}
        codes = {c.strip() for c in (args.codes or "").split(",") if c.strip()}
        if sectors or codes:
            stocks = [s for s in stocks if s["sector"] in sectors or s["code"] in codes]
        if args.limit:
            stocks = stocks[: args.limit]
        if not stocks:
            raise SystemExit("고른 종목이 없다 — --sectors/--codes 를 확인하라")
        add("stocks", write.upsert_stocks(con, stocks))
        con.commit()
        print(f"🧺 {len(stocks)}종목 ({', '.join(sorted(sectors)) or '전체'})")

        # 3) 업종지수(지도 전용은 없다)
        if not map_only:
            _collect_indexes(rest, con, {s["sector"] for s in stocks}, anchor, oldest=oldest, add=add, failed=failed,
                             names=names, cal_rows=cal_rows)
            con.commit()

        # 4) 종목별: 수급(ka10059 여러 쪽) · 수정·무수정 일봉(ka10081) · 주식수(ka10001)
        snap = fetch.iso(anchor)
        done = write.done_codes(con, asof, map_only=map_only, oldest=fetch.iso(oldest)) if args.resume else set()
        if done:
            print(f"↪ 이어 받기: {len(done)}종목은 이미 끝났다({asof})")
        for i, s in enumerate(stocks, 1):
            code = s["code"]
            if code in done:
                continue
            try:
                n_sd, first, info = collect_flows(broker, con, code, fetch.iso(oldest), fetch.iso(anchor),
                                                  days=args.days)
                if first > fetch.iso(oldest):
                    if info.get("more"):
                        # 서버는 더 있다는데 쪽 상한에서 멈췄다 — 신규 상장과 구분해 실패로 센다. 받은 쪽도 저장하지 않는다.
                        raise FlowTruncated(f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다")
                    else:
                        notes.append([code, broker.flow_label, f"이력 시작 {first}(상장·이전상장 이후분)"])
                add("supply_demand", n_sd)
                if not map_only:
                    _collect_prices(rest, con, code, anchor, oldest=oldest, snap=snap, no_raw=args.no_raw, add=add,
                                    failed=failed)
                write.mark_done(con, code, asof, run_id, map_only=map_only, oldest=fetch.iso(oldest))
                con.commit()
            except STOP_RUN:
                con.rollback()
                raise
            except FlowTruncated as e:
                con.rollback()
                failed.append([code, broker.flow_label, str(e)])
            except Exception as e:  # noqa: BLE001 — 종목 단위로 격리(quant-airflow combined.py 와 같다)
                con.rollback()
                failed.append([code, "-", mask(f"{type(e).__name__}: {e}")[:200]])
            if i % 10 == 0 or i == len(stocks):
                print(f"  [{i}/{len(stocks)}] 호출 {broker.total_calls} · 실패 {len(failed)}")
        ok = len([f for f in failed if f[1] != "ka20006"]) <= MAX_FAIL_RATE * len(stocks)
    except BusyWindow as e:
        con.rollback()
        interrupted = str(e)
        print(f"⏸ {interrupted}", file=sys.stderr)
    finally:
        con.rollback()                       # Ctrl-C 로 끊긴 종목의 반쪽(수급만 있고 일봉은 없는)을 finish_run 이 커밋하지 않게
        if interrupted:
            notes.append(["-", "busy", interrupted])
        write.finish_run(con, run_id, calls=dict(broker.calls), rows=rows, failed=failed, ok=ok, asof=asof,
                         notes=notes)
        con.close()
        print(json.dumps({"ok": ok, "interrupted": bool(interrupted), "calls": dict(broker.calls),
                          "retries": dict(broker.retries), "reissues": broker.reissues, "rows": rows,
                          "failed": failed[:20], "n_failed": len(failed), "notes": notes[:20]},
                         ensure_ascii=False, indent=1))
    if interrupted:
        return EXIT_BUSY
    return 0 if ok else 1


def cmd_daily(args: argparse.Namespace) -> int:
    """마지막 저장일부터 끝날(:func:`target_day`)까지 — 종목마다 자기 마지막 저장일을 다시 받아 덮는다.

    대상은 수급이 저장된 종목 중 지금 상장 목록에 있는 것 + 그 섹터에서 처음 받는 종목이다(조각으로 백필했으면 조각 그대로).
    처음 받는 종목은 신규 상장일 수도, 끊긴 백필이 못 받은 것일 수도 있다 — 그 섹터에 저장된 첫날부터 받는다(신규 상장은 짧게 끝난다).
    일봉까지 받는 실행은 수급만 있는 종목(지도 전용 백필)도 대상으로 본다.
    끝날에 이미 끝난 종목(``collect_done``)·끝날까지 찬 종목은 건너뛴다 — 다 찼으면 키움을 부르지 않는다.

    Args:
        args: 파싱한 CLI 인자(``db``·``map_only``·``no_raw``·``broker`` 등).

    Returns:
        종료코드 — 이미 최신이거나 실패율이 :data:`MAX_FAIL_RATE` 이하면 0, 넘으면 1, 운영 창으로 멈춤 :data:`EXIT_BUSY`.

    Raises:
        SystemExit: 키움 밖 증권사인데 지도 전용이 아니거나, 저장된 수급이 없거나, 거래소 기준이 다르거나,
            끝날을 KRX 달력으로 가르지 못할 때.
        CallBudgetExceeded: 호출 상한에 닿았을 때(끝낸 종목은 커밋돼 있다).
        TokenConflict: 토큰이 계속 무효일 때.
        BrokerAuthError: 증권사 토큰을 받지 못했거나 다시 받은 토큰도 거절됐을 때(끝낸 종목은 커밋돼 있다).
    """
    _require_map_only(args, args.map_only)
    end = target_day(_now_kst())
    con = write.open_db(args.db)
    last_by_code = dict(con.execute("SELECT code, max(date) FROM supply_demand GROUP BY code").fetchall())
    if not last_by_code:
        con.close()
        raise SystemExit("저장된 수급이 없다 — 먼저 universe 로 목록을 받고 backfill 로 채운다")
    done = write.done_codes(con, end, map_only=args.map_only)
    last_bar = last_by_code if args.map_only else \
        dict(con.execute("SELECT code, max(date) FROM daily_bars GROUP BY code").fetchall())
    stale = {c: d for c, d in last_by_code.items() if min(d, last_bar.get(c, "")) < end and c not in done}
    if not stale:
        con.close()
        print(f"✅ 이미 최신이다({end}) — 키움을 부르지 않는다")
        return 0
    held = dict(con.execute("SELECT code, sector FROM stocks").fetchall())
    sectors = {held[c] for c in last_by_code if held.get(c)}
    newest = max(last_by_code.values())
    first_by_sector: dict[str, str] = {}
    for c, d in con.execute("SELECT code, min(date) FROM supply_demand GROUP BY code").fetchall():
        if held.get(c):
            first_by_sector[held[c]] = min(d, first_by_sector.get(held[c], d))

    broker = _broker(args, only=map_only_trs if args.map_only else None)
    guard_venue(con, broker)
    run_id = write.start_run(con, "daily-map" if args.map_only else "daily", end)
    anchor = end.replace("-", "")
    rows: dict = {}
    failed: list = []
    notes: list = []

    def add(table: str, n: int) -> None:
        """표별 쓴 행 수를 실행 합계에 더한다.

        Args:
            table: 표 이름.
            n: 쓴 행 수.
        """
        rows[table] = rows.get(table, 0) + n

    ok = False
    interrupted = ""
    targets: list = []
    try:
        listed = {s["code"]: s for s in listing(broker, con)}
        for code in sorted(c for c in stale if c not in listed):
            notes.append([code, broker.list_label, "상장 목록에 없다(폐지·이전상장?) — 받지 않는다"])
            write.mark_done(con, code, end, run_id, map_only=args.map_only, oldest=end)
        new = sorted(c for c, s in listed.items() if c not in last_by_code and s["sector"] in sectors)
        targets = sorted(c for c in stale if c in listed) + new
        add("stocks", write.upsert_stocks(con, [listed[c] for c in targets]))
        if not args.map_only:
            # 지도 전용으로만 받아 온 저장소엔 업종지수가 없다 — 수급의 첫날부터 받는다.
            has_index = con.execute("SELECT 1 FROM sector_index LIMIT 1").fetchone()
            index_from = newest if has_index else min(first_by_sector.values(), default=newest)
            _collect_indexes(broker.api, con, {listed[c]["sector"] for c in targets}, anchor,
                             oldest=index_from.replace("-", ""), add=add, failed=failed)
        con.commit()
        print(f"📅 ~ {end} · {len(targets)}종목(처음 받는 종목 {len(new)}){' · 지도 전용' if args.map_only else ''}")

        for i, code in enumerate(targets, 1):
            since = last_by_code.get(code) or first_by_sector[listed[code]["sector"]]
            try:
                n_sd, first, info = collect_flows(broker, con, code, since, end, days=_gap_days(since, end) + 1)
                if first > since and info.get("more"):
                    raise FlowTruncated(f"잘림: {info.get('pages')}쪽에서 멈춰 {first} 앞을 못 받았다(마지막 저장일 {since})")
                add("supply_demand", n_sd)
                lo = con.execute("SELECT min(d) FROM (SELECT min(date) d FROM daily_bars WHERE code = ? "
                                 "UNION ALL SELECT min(date) FROM supply_demand WHERE code = ?)", (code, code)).fetchone()[0]
                if not args.map_only:
                    # 저장된 구간 전체를 한 응답으로 다시 쓴다 — 새 기업행동이 옛 수정주가를 바꿔도 이음매가 없다. 수급의 첫날부터라
                    # 일봉 없이 수급만 저장된 종목(지도 전용 백필)도 빈 데 없이 찬다.
                    _collect_prices(broker.api, con, code, anchor, oldest=(lo or since).replace("-", ""), snap=end,
                                    no_raw=args.no_raw, add=add, failed=failed)
                write.mark_done(con, code, end, run_id, map_only=args.map_only, oldest=lo or since)
                con.commit()
            except STOP_RUN:
                con.rollback()
                raise
            except FlowTruncated as e:
                con.rollback()
                failed.append([code, broker.flow_label, str(e)])
            except Exception as e:  # noqa: BLE001 — 종목 단위로 격리
                con.rollback()
                failed.append([code, "-", mask(f"{type(e).__name__}: {e}")[:200]])
            if i % 50 == 0 or i == len(targets):
                print(f"  [{i}/{len(targets)}] 호출 {broker.total_calls} · 실패 {len(failed)}")
        ok = len([f for f in failed if f[1] != "ka20006"]) <= MAX_FAIL_RATE * max(len(targets), 1)
    except BusyWindow as e:
        con.rollback()
        interrupted = str(e)
        notes.append(["-", "busy", interrupted])
        print(f"⏸ {interrupted}", file=sys.stderr)
    finally:
        con.rollback()                       # 끊긴 종목의 반쪽을 finish_run 이 커밋하지 않게(cmd_backfill 과 같다)
        write.finish_run(con, run_id, calls=dict(broker.calls), rows=rows, failed=failed, ok=ok, asof=end,
                         notes=notes)
        con.close()
        print(json.dumps({"ok": ok, "interrupted": bool(interrupted), "asof": end, "calls": dict(broker.calls),
                          "retries": dict(broker.retries), "rows": rows, "failed": failed[:20],
                          "n_failed": len(failed), "notes": notes[:20]}, ensure_ascii=False, indent=1))
    if interrupted:
        return EXIT_BUSY
    return 0 if ok else 1


#: 섹터 표 CSV 의 머리 이름 → 열. 영문(``code,sector[,name,market]``) 또는 KRX 정보데이터시스템 '업종분류 현황'
#: 내려받기의 한글 머리(``종목코드,종목명,시장구분,업종명``).
SECTOR_CSV_HEADERS = {"code": "code", "종목코드": "code", "sector": "sector", "업종명": "sector",
                      "name": "name", "종목명": "name", "market": "market", "시장구분": "market"}
#: CSV 시장 구분 → ``stocks.market``(키움 ``marketName`` 과 같은 글자). 밖(코넥스 등)은 목록에 넣지 않는다.
CSV_MARKETS = {"KOSPI": "거래소", "유가증권": "거래소", "거래소": "거래소", "KOSDAQ": "코스닥", "코스닥": "코스닥"}


def _read_text(path: str) -> str:
    """UTF-8(BOM 허용), 아니면 CP949 — KRX 내려받기 CSV 는 CP949 다.

    Args:
        path: 읽을 파일 경로.

    Returns:
        디코드한 본문.
    """
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp949")


def read_stock_csv(path: str) -> list[dict[str, str]]:
    """섹터 표 CSV → ``[{"code", "sector", "name", "market"}]``(이름·시장은 열이 없으면 빈 값). 머리는 :data:`SECTOR_CSV_HEADERS`.

    숫자 코드는 앞 0 을 채운다(스프레드시트가 ``000120`` 을 ``120`` 으로 만든다). 코드나 섹터가 빈 줄은 뺀다.

    Args:
        path: CSV 파일 경로(UTF-8 또는 CP949).

    Returns:
        ``code``·``sector``·``name``·``market`` 문자열 사전 목록.

    Raises:
        SystemExit: 머리줄에 코드·섹터 열이 없을 때.
    """
    reader = csv.DictReader(io.StringIO(_read_text(path)))
    cols = {SECTOR_CSV_HEADERS[h.strip()]: h for h in (reader.fieldnames or []) if h and h.strip() in SECTOR_CSV_HEADERS}
    if not {"code", "sector"} <= set(cols):
        raise SystemExit(f"⏹ {path}: 머리줄에 code,sector(또는 종목코드,업종명)가 있어야 한다")
    out: list[dict] = []
    for row in reader:
        rec = {k: (row.get(cols[k]) or "").strip() if k in cols else "" for k in ("code", "sector", "name", "market")}
        rec["code"] = rec["code"].zfill(6) if rec["code"].isdigit() else rec["code"]
        if rec["code"] and rec["sector"]:
            out.append(rec)
    return out


def read_sector_csv(path: str) -> dict[str, str]:
    """섹터 표 CSV → ``{6자리 코드: 섹터}``(:func:`read_stock_csv`).

    Args:
        path: CSV 파일 경로.

    Returns:
        종목코드 → 섹터 이름 사전.

    Raises:
        SystemExit: 머리줄에 코드·섹터 열이 없을 때.
    """
    return {r["code"]: r["sector"] for r in read_stock_csv(path)}


def csv_listing(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """CSV 행 중 ``stocks`` 에 새로 넣을 수 있는 보통주 — 이름·시장(코스피·코스닥)이 있고 코드가 6자리(영문 섞인 새 코드 포함), 끝자리 0.

    Args:
        rows: :func:`read_stock_csv` 행.

    Returns:
        ``stocks`` 행 사전 목록(섹터·종류는 빈 값, 출처 ``None``).
    """
    out = []
    for r in rows:
        market = CSV_MARKETS.get(r["market"].upper() if r["market"].isascii() else r["market"])
        s = {"code": r["code"], "name": r["name"], "market": market or "", "sector": "", "kind": "",
             "sector_source": None}
        if r["name"] and market and fetch.is_stock_code(r["code"]) and fetch.is_common_stock(s):
            out.append(s)
    return out


def cmd_sectors(args: argparse.Namespace) -> int:
    """자기 섹터 표 → ``stocks.sector``(출처 ``csv:<이름>``). 증권사를 부르지 않는다.

    ``--add-missing`` 이면 표에 이름·시장이 있는 보통주 중 ``stocks`` 에 없는 것을 먼저 넣는다 — 전 종목 목록 API 가 없는
    증권사(한국투자·NH)로 수집할 때의 종목 목록이 된다.

    Args:
        args: 파싱한 CLI 인자(``db``·``csv``·``label``·``add_missing``).

    Returns:
        종료코드 — 바꾼 종목이 있으면 0, 없으면 1.

    Raises:
        SystemExit: CSV 머리줄에 코드·섹터 열이 없을 때.
    """
    rows = read_stock_csv(args.csv)
    label = args.label or os.path.splitext(os.path.basename(args.csv))[0]
    con = write.open_db(args.db)
    added = 0
    try:
        if args.add_missing:
            have = {r[0] for r in con.execute("SELECT code FROM stocks").fetchall()}
            added = write.upsert_stocks(con, [s for s in csv_listing(rows) if s["code"] not in have])
        got = write.import_sectors(con, {r["code"]: r["sector"] for r in rows}, label)
        con.commit()
    finally:
        con.close()
    print(json.dumps({"ok": got["updated"] > 0, "source": write.CSV_SOURCE + label, "rows": len(rows),
                      "added": added, "updated": got["updated"], "unknown": len(got["unknown"]),
                      "unknown_head": got["unknown"][:5]}, ensure_ascii=False, indent=1))
    if not got["updated"]:
        print("⏹ 바꾼 종목이 없다 — 먼저 universe 로 종목 목록을 받거나, 이름·시장 열이 있는 표에 --add-missing 을 준다",
              file=sys.stderr)
        return 1
    return 0


def cmd_equiv(args: argparse.Namespace) -> int:
    """증권사 대조 — 같은 기간·종목을 그 증권사와 키움으로 받은 두 sqlite 를 맞댄다. 증권사를 부르지 않는다.

    출력은 일치 여부·칸 수·최대 상대오차뿐이다(실데이터 숫자 없음) — 검증 이슈(``.github/ISSUE_TEMPLATE/broker-verify.yml``)에 붙인다.
    종료코드: 일치 0 · 불일치 1 · 판정 불가 2.

    Args:
        args: 파싱한 CLI 인자(``db``·``against``·``broker``·``sectors``).

    Returns:
        종료코드 — 일치 0, 불일치 1, 판정 불가 2.

    Raises:
        SystemExit: 두 sqlite 중 하나가 없거나 :func:`.equiv.broker_equiv` 가 멈출 때.
    """
    from .equiv import BROKER_EQUIV_KEYS, broker_equiv
    sectors = [x.strip() for x in (args.sectors or "").split(",") if x.strip()]
    for p in (args.db, args.against):
        if not os.path.isfile(p):
            raise SystemExit(f"⏹ {p} 가 없다")
    res = broker_equiv(args.db, args.against, args.broker, sectors=sectors or None)
    print(json.dumps({k: res[k] for k in BROKER_EQUIV_KEYS}, ensure_ascii=False, indent=1))
    print("ℹ️ 위 결과에는 실데이터 숫자가 없다(일치 여부·칸 수·최대 상대오차뿐) — 검증 이슈에 그대로 붙여도 된다.",
          file=sys.stderr)
    return {"일치": 0, "불일치": 1}.get(res["verdict"], 2)


def cmd_reseed(args: argparse.Namespace) -> int:
    """저장된 스냅숏·기업행동으로 주식수 시드를 다시 만든다(증권사를 부르지 않는다).

    Args:
        args: 파싱한 CLI 인자(``db``).

    Returns:
        종료코드 0.
    """
    con = write.open_db(args.db)
    try:
        print(f"시드 {reseed(con)}행")
    finally:
        con.close()
    return 0


def cmd_dart_shares(args: argparse.Namespace) -> int:
    """DART 분기 발행주식총수 → ``shares_outstanding_history``(출처 dart) → 시드 다시 계산. 키움은 부르지 않는다.

    Args:
        args: 파싱한 CLI 인자(``db``·``env_file``·``codes``·``since``·``until``·``dart_rate``·``dart_max_calls``).

    Returns:
        종료코드 — 다 물었으면 0, 상한·DART 오류로 멈췄거나 오류 상태(점검 등)로 답한 칸이 있으면 1(받은 칸은 반영한다).

    Raises:
        MissingKeys: DART 인증키가 없을 때.
        SystemExit: 물을 종목·분기가 없을 때.
    """
    key = load_dart_key(args.env_file)
    con = write.open_db(args.db)
    client = dart.DartClient(key, rate=args.dart_rate, max_calls=args.dart_max_calls)
    run_id = write.start_run(con, "dart-shares")
    codes = sorted({c.strip() for c in (args.codes or "").split(",") if c.strip()} or
                   {r[0] for r in con.execute("SELECT code FROM stocks").fetchall()})
    since = args.since or con.execute("SELECT min(date) FROM supply_demand").fetchone()[0]
    until = args.until or datetime.now(KST).strftime("%Y-%m-%d")
    plan = dart.periods(since, until) if since else []
    stats: dict = {}
    rows: dict = {}
    notes: list = []
    ok = False
    try:
        if not plan or not codes:
            raise SystemExit("물을 종목·분기가 없다 — 먼저 backfill 하거나 --codes/--since 를 준다")
        print(f"🗂 DART {len(codes)}종목 × {len(plan)}분기({plan[0][2]} ~ {plan[-1][2]})", file=sys.stderr)
        stats = dart.fetch_history(con, client, codes, plan,
                                   progress=lambda m: print(m, file=sys.stderr))
        # 값·자료 없음·보통주 없음 말고는 답을 못 받은 것이다(800 점검, 비JSON) — 다시 돌리면 그 칸만 묻는다.
        unanswered = {k: n for k, n in stats["status"].items() if k not in (dart.OK, dart.NO_DATA, dart.NO_COMMON)}
        ok = not unanswered
        if unanswered:
            notes.append(["-", "dart", f"답을 못 받은 칸 {sum(unanswered.values())}개(상태 {unanswered}) — 다시 돌린다"])
            print(f"⏹ DART 가 {sum(unanswered.values())}칸에 오류 상태로 답했다({unanswered}) — 나중에 다시 돌린다", file=sys.stderr)
    except (CallBudgetExceeded, dart.DartError) as e:
        notes.append(["-", "dart", mask(str(e))])
        print(f"⏹ {mask(str(e))}", file=sys.stderr)
    finally:
        # 원장에 이미 받은 칸은 반영한다(멈춘 실행도 받은 만큼은 쓴다 — 다시 돌리면 남은 칸만 묻는다).
        applied = dart.apply_history(con, codes)
        rows = {"dart": applied["rows"], "dart_moved": applied["moved"], "seed": reseed(con, codes)}
        for code, d, n in applied["dropped"]:
            notes.append([code, "dart", f"단위 오류로 버림 {d} {n}"])
        for code, d in applied["unresolved"]:
            notes.append([code, "dart", f"{d} 값이 뒤 기업행동을 다시 세도 안 세도 다음 실측과 안 맞는다(병합·증자 겹침)"])
        failed = [[c, "dart", "corp_code 없음"] for c in stats.get("no_corp", [])]
        write.finish_run(con, run_id, calls={f"dart:{k}": v for k, v in client.calls.items()}, rows=rows,
                         failed=failed, ok=ok, notes=notes)
        con.close()
        print(json.dumps({"ok": ok, "calls": dict(client.calls), "total_calls": client.total_calls,
                          "asked": stats.get("asked", 0), "skipped": stats.get("skipped", 0),
                          "status": dict(stats.get("status", {})), "rows": rows, "failed": failed,
                          "notes": notes[:20]}, ensure_ascii=False, indent=1))
    return 0 if ok else 1


def _broker_arg(p: argparse.ArgumentParser) -> None:
    """서브커맨드에 ``--broker``·``--i-understand-ls-terms`` 를 더한다.

    Args:
        p: 서브커맨드 파서.
    """
    p.add_argument("--broker", choices=list(BROKERS), default=DEFAULT_BROKER,
                   help=f"수급을 받을 증권사 어댑터(기본 {DEFAULT_BROKER}). 키움 밖은 지도 전용(--map-only)만 — docs/byo/brokers.md")
    p.add_argument("--i-understand-ls-terms", action="store_true",
                   help="LS 약관 경고(3개월 주문체결 20회 이하는 해지 사유)를 읽고 받아들인다 — --broker ls 에 필요")


def main(argv: "list[str] | None" = None) -> int:
    """``sector-flow-collect`` 진입점 — 서브커맨드를 골라 부른다.

    Args:
        argv: 명령행 인자. ``None`` 이면 ``sys.argv``.

    Returns:
        서브커맨드의 종료코드. 호출 상한에 닿거나 증권사 토큰이 실패하면(``BrokerAuthError``) 1.

    Raises:
        SystemExit: 인자가 틀리거나, 키가 없거나(갈 길 한 줄), 서브커맨드가 멈출 때.
    """
    ap = argparse.ArgumentParser(prog="sector-flow-collect", description=__doc__.splitlines()[0])
    cs = CollectSettings.from_env()
    ap.add_argument("--env-file", default=cs.env_file,
                    help="KIWOOM_APP_KEY/SECRET 가 든 .env(환경변수가 먼저)")
    ap.add_argument("--rate", type=float, default=None,
                    help="요청 속도[req/s] — 기본은 증권사마다(키움 TR 하나 0.9, 한국투자 5). 증권사 공지 상한은 넘지 않는다")
    ap.add_argument("--max-calls", type=int, default=3000, help="이 실행의 총 호출 상한")
    ap.add_argument("--busy-file", default=cs.busy_file,
                    help="같은 앱키를 쓰는 다른 프로그램의 운영 창(TOML). 없으면 창 없음 + 경고")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sm = sub.add_parser("smoke", help="TR 6개를 한 번씩 불러 응답 모양만 찍는다")
    sm.add_argument("--code", default="005930")
    un = sub.add_parser("universe", help="코스피·코스닥 전 종목·업종 목록(키움 ka10099) → stocks")
    un.add_argument("--db", required=True, help="sqlite 경로")
    _broker_arg(un)
    bf = sub.add_parser("backfill", help="조각 백필(--sectors 를 안 주면 전 시장)")
    bf.add_argument("--db", required=True, help="sqlite 경로")
    _broker_arg(bf)
    bf.add_argument("--days", type=int, default=None,
                    help=f"거래일 수(기본 {BACKFILL_DAYS}, --map-only 면 {MAP_ONLY_DAYS})")
    bf.add_argument("--map-only", action="store_true",
                    help="지도 전용 — 종목 목록·수급(ka10099·ka10059)만 부른다(종목당 약 1~3회). 끝날은 KRX 달력")
    bf.add_argument("--sectors", default="", help="쉼표로 준 키움 업종명(stocks.sector)")
    bf.add_argument("--codes", default="", help="쉼표로 준 종목코드(섹터와 합집합)")
    bf.add_argument("--limit", type=int, default=0)
    bf.add_argument("--no-raw", action="store_true", help="무수정 일봉(daily_bars_raw)을 건너뛴다")
    bf.add_argument("--resume", action="store_true", help="같은 기준일에 이미 끝난 종목을 건너뛴다")
    dl = sub.add_parser("daily", help="마지막 저장일부터 오늘(KRX 거래일, 20시 KST 뒤)까지 증분 — 다시 돌리면 이어 받는다")
    dl.add_argument("--db", required=True, help="sqlite 경로(먼저 backfill)")
    _broker_arg(dl)
    dl.add_argument("--map-only", action="store_true",
                    help="지도 전용 — 종목 목록·수급(ka10099·ka10059)만 부른다(종목당 약 1회)")
    dl.add_argument("--no-raw", action="store_true", help="무수정 일봉(daily_bars_raw)을 건너뛴다")
    sc = sub.add_parser("sectors", help="자기 섹터 표(CSV: code,sector) → stocks.sector. 증권사 목록이 덮지 않는다(호출 없음)")
    sc.add_argument("--db", required=True, help="sqlite 경로(먼저 universe)")
    sc.add_argument("--csv", required=True, help="머리줄 code,sector(또는 KRX 내려받기의 종목코드,업종명)인 CSV")
    sc.add_argument("--label", help="섹터 출처 이름(지도에 '사용자 표(이름)'으로 나온다, 기본: 파일 이름)")
    sc.add_argument("--add-missing", action="store_true",
                    help="표에 이름·시장(name,market 또는 종목명,시장구분)이 있는 보통주 중 stocks 에 없는 것을 넣는다 — "
                         "목록 API 가 없는 증권사용")
    eq = sub.add_parser("equiv", help="증권사 어댑터 대조 — 그 증권사 sqlite 와 키움 sqlite(같은 기간·종목)를 맞댄다(호출 없음)")
    eq.add_argument("--broker", required=True, choices=[b for b in BROKERS if b != "kiwoom"], help="--db 를 채운 어댑터")
    eq.add_argument("--db", required=True, help="--broker 로 받은 sqlite")
    eq.add_argument("--against", required=True, help="같은 기간·종목을 키움으로 받은 sqlite")
    eq.add_argument("--sectors", default="", help="쉼표로 준 키움 업종명만 본다(기본: 겹치는 전부)")
    rs = sub.add_parser("reseed", help="저장된 스냅숏·기업행동으로 주식수 시드를 다시 만든다(호출 없음)")
    rs.add_argument("--db", required=True)
    ds = sub.add_parser("dart-shares", help="DART 분기 발행주식총수로 주식수 이력을 채운다(본인 DART_API_KEY, 선택)")
    ds.add_argument("--db", required=True)
    ds.add_argument("--codes", default="", help="쉼표로 준 종목코드(기본: stocks 전부)")
    ds.add_argument("--since", help="이 날을 덮는 분기말부터(기본: 첫 수급일)")
    ds.add_argument("--until", help="이 날 이하 마지막 분기말까지(기본: 오늘)")
    ds.add_argument("--dart-rate", type=float, default=1.0, help="DART 속도[req/s] (기본 1.0)")
    ds.add_argument("--dart-max-calls", type=int, default=1000, help="이 실행의 DART 호출 상한(기본 1000)")
    args = ap.parse_args(argv)
    try:
        return {"smoke": cmd_smoke, "universe": cmd_universe, "backfill": cmd_backfill, "daily": cmd_daily,
                "reseed": cmd_reseed, "dart-shares": cmd_dart_shares, "sectors": cmd_sectors,
                "equiv": cmd_equiv}[args.cmd](args)
    except MissingKeys as e:
        # 처음 치는 사람이 가장 먼저 만나는 실패다 — 트레이스백 대신 갈 길 한 줄(docs/byo/quickstart.md §1).
        raise SystemExit(f"⏹ {e} --env-file 로 키 파일을 주거나 환경변수를 둔다(docs/byo/quickstart.md)") from None
    except CallBudgetExceeded as e:
        # 끝낸 종목은 이미 커밋됐다 — 같은 명령을 다시 치면 이어 받는다.
        print(f"⏹ {mask(str(e))} — --max-calls 를 올리고 같은 명령을 다시 친다(backfill 은 --resume)", file=sys.stderr)
        return 1
    except BrokerAuthError as e:
        # 키·권한 문제라 다음 종목도 같다 — 종목마다 토큰을 다시 요청하지 않고 여기서 멈춘다(이슈 #124).
        print(f"⏹ {mask(str(e))} — 증권사 키(--env-file)와 이용 신청 상태를 확인하고 같은 명령을 다시 친다"
              "(backfill 은 --resume)", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
