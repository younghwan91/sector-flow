"""증권사 어댑터의 공통 모양 — 능력(:class:`Capability`)·설정(:class:`Settings`)·어댑터(:class:`Broker`)·수급 행.

어댑터는 두 가지만 한다: 전 종목 목록(``stocks`` 행)과 종목 하나의 일별 투자자 순매매(``supply_demand`` 행). 나머지(일봉·주식수·
업종지수)는 키움 전체 수집에만 있다(``run.py`` 가 키움 클라이언트로 직접 부른다). 조사·필드 대응은 ``docs/byo/brokers.md`` §4.

수급 행은 ``storage.SCHEMA`` 의 ``supply_demand`` 열 그대로다. 증권사가 주지 않는 주체는 **``None``(모름)** 이다 — 0 은
"순매매 없음" 이라 뜻이 다르다(``CLAUDE.md`` 데이터 함정). 어느 칸이 늘 ``None`` 인지는 :attr:`Capability.actors` 가 말한다.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Protocol, runtime_checkable

from sectorflow.storage import INVESTOR_COLUMNS

#: 거래소 기준. sector-flow 의 기존 리포트는 KRX 단독이다(``sectorflow.basis.DATA_BASIS``).
VENUE_KRX = "KRX"
#: KRX·넥스트레이드 통합 — 거래소를 고를 수 없는 증권사(토스).
VENUE_KRX_NXT = "KRX+NXT"
VENUES = (VENUE_KRX, VENUE_KRX_NXT)

#: ``supply_demand`` 한 행의 열 순서 — ``write.upsert_supply_demand`` 의 튜플 순서와 같다.
SD_FIELDS: tuple[str, ...] = ("code", "date", "close", "flu_rt", "acc_trde_qty", *INVESTOR_COLUMNS, "source")

#: ``transport(method, url, headers, body, timeout) -> (status, response_headers, json_body)`` — GET 이면 ``body`` 가 쿼리다.
#: 키움 어댑터는 이것을 키움 클라이언트의 4인자 전송(POST)으로 감싼다.
Transport = Callable[[str, str, dict, dict, float], "tuple[int, dict[str, str], dict]"]


class NoListing(RuntimeError):
    """이 증권사는 전 종목 목록 API 가 없다(:attr:`Broker.lists_stocks` 거짓) — 저장된 ``stocks`` 를 쓴다."""


@dataclass(frozen=True)
class Capability:
    """어댑터가 무엇을 주는가.

    Attributes:
        actors: ``storage.INVESTOR_COLUMNS`` 중 이 증권사가 주는 주체. 밖의 칸은 늘 ``None``.
        venue: :data:`VENUE_KRX` 또는 :data:`VENUE_KRX_NXT`.
        verified: 실제 키로 받은 값을 키움과 대조(``sector-flow-collect equiv``)해 맞았나. 거짓이면 지도에 "미검증 어댑터".
        terms_note: 약관상 주의 한 줄 — 시작할 때 찍는다.
    """

    actors: frozenset[str]
    venue: str
    verified: bool
    terms_note: str

    def __post_init__(self) -> None:
        """필드를 검사한다.

        Raises:
            ValueError: 모르는 주체 칸, 모르는 거래소 기준, 비었거나 여러 줄인 ``terms_note`` 일 때.
        """
        unknown = set(self.actors) - set(INVESTOR_COLUMNS)
        if unknown:
            raise ValueError(f"모르는 주체 칸: {sorted(unknown)}")
        if self.venue not in VENUES:
            raise ValueError(f"거래소 기준은 {VENUES} 중 하나다: {self.venue!r}")
        if not self.terms_note.strip() or "\n" in self.terms_note:
            raise ValueError("terms_note 는 비지 않은 한 줄이다")

    @property
    def missing(self) -> tuple[str, ...]:
        """주지 않는 주체 칸 — ``INVESTOR_COLUMNS`` 순서.

        Returns:
            :attr:`actors` 밖의 주체 칸 이름들.
        """
        return tuple(c for c in INVESTOR_COLUMNS if c not in self.actors)


@dataclass(frozen=True)
class Settings:
    """어댑터를 만드는 데 필요한 것 — CLI 인자에서 온다(``run._broker``).

    ``rate`` 가 ``None`` 이면 어댑터의 기본 속도다. ``guard`` 는 요청 직전마다 부른다(운영 창, :mod:`..busy`).
    ``accepted_terms`` 는 사용자가 명시적으로 받아들인 약관 경고의 증권사 이름들이다(LS). ``transport`` 는 테스트가 바꿔 끼운다.

    Attributes:
        env_file: 키를 읽을 env 파일 경로. None 이면 기본 위치.
        rate: 초당 요청 수. None 이면 어댑터 기본.
        max_calls: 이 세션의 요청 상한. None 이면 상한 없음.
        guard: 요청 직전마다 부르는 함수(운영 창 검사).
        notice: 사용자에게 알릴 한 줄을 받는 함수.
        accepted_terms: 약관 경고를 받아들인 증권사 이름들.
        transport: HTTP 전송 함수(:data:`Transport`). None 이면 실제 네트워크.
    """

    env_file: "str | None" = None
    rate: "float | None" = None
    max_calls: "int | None" = None
    guard: "Callable[[], None] | None" = None
    notice: "Callable[[str], None] | None" = None
    accepted_terms: frozenset[str] = frozenset()
    transport: "Transport | None" = None


@runtime_checkable
class Broker(Protocol):
    """증권사 어댑터 하나(세션 하나). 호출 회계(``calls``·``retries``·``reissues``)는 실행 원장(``collect_runs``)에 실린다.

    Attributes:
        name: 어댑터 이름(수급 행 ``source``).
        capability: 이 어댑터의 능력.
        list_label: 원장의 종목 목록 요청 칸 이름.
        flow_label: 원장의 수급 요청 칸 이름.
        lists_stocks: 전 종목 목록을 API 로 주나.
        calls: 요청 칸 이름별 요청 수.
        retries: 요청 칸 이름별 재시도 수.
        reissues: 토큰을 다시 받은 횟수.
    """

    name: str
    capability: Capability
    #: 원장(``collect_runs`` 의 failed·notes)의 요청 칸 이름 — 종목 목록·수급 요청(키움 ``ka10099``·``ka10059``).
    list_label: str
    flow_label: str
    #: 전 종목 목록을 API 로 주나. 거짓이면 :meth:`universe` 가 :class:`NoListing` 이고 ``run.py`` 가 저장된 ``stocks`` 를 쓴다.
    lists_stocks: bool
    calls: Counter[str]
    retries: Counter[str]
    reissues: int

    @property
    def total_calls(self) -> int:
        """이 세션의 요청 수 합.

        Returns:
            :attr:`calls` 의 합.
        """
        ...

    def universe(self) -> list[dict[str, Any]]:
        """코스피·코스닥 보통주 — ``stocks`` 행(``code``·``name``·``market``·``sector``·``kind``·``sector_source``).

        ``sector`` 는 빈 값일 수 있다(그 증권사가 업종을 주지 않거나 쓰지 않는다 — 토스의 다중 소속 섹터). 주면
        ``sector_source`` 는 어댑터 이름이다. 저장된 다른 출처의 섹터는 ``write.upsert_stocks`` 가 지킨다.

        Returns:
            ``stocks`` 행 dict 목록.

        Raises:
            NoListing: 전 종목 목록 API 가 없는 증권사일 때.
        """
        ...

    def investor_daily(self, code: str, start: str, end: str, *, days: "int | None" = None,
                       info: "dict[str, Any] | None" = None) -> list[dict[str, Any]]:
        """``start``~``end``(YYYY-MM-DD, 양끝 포함)의 ``supply_demand`` 행(:data:`SD_FIELDS` 키의 dict).

        ``days`` 는 그 구간의 거래일 수(쪽 수를 정하는 힌트). ``info`` 를 주면 ``{"more": bool}`` 을 채운다 — 서버는 더
        있다는데 쪽 상한에서 멈췄다(잘림)는 뜻이다(``"pages"`` 에 받은 쪽 수). 신규 상장의 짧은 이력과 가르는 데 쓴다.

        Args:
            code: 6자리 종목코드.
            start: 첫날(YYYY-MM-DD).
            end: 끝날(YYYY-MM-DD).
            days: 구간의 거래일 수 힌트.
            info: 주면 ``more``·``pages`` 를 채운다.

        Returns:
            ``supply_demand`` 행 dict 목록.
        """
        ...


def sd_row(code: str, date: str, *, close: "int | None", flu_rt: "float | None", acc_trde_qty: "int | None",
           actors: "dict[str, int | None]", source: str) -> dict[str, Any]:
    """수급 행 하나 — ``actors`` 에 없는 주체 칸은 ``None``(모름).

    Args:
        code: 6자리 종목코드.
        date: 날짜(YYYY-MM-DD).
        close: 종가(원). 모르면 None.
        flu_rt: 등락률. 모르면 None.
        acc_trde_qty: 누적 거래량(주). 모르면 None.
        actors: 주체 칸 → 순매매 수량(주). 없는 주체는 None 으로 채운다.
        source: 어댑터 이름.

    Returns:
        :data:`SD_FIELDS` 키의 수급 행.

    Raises:
        ValueError: ``actors`` 에 모르는 주체 칸이 있을 때.
    """
    unknown = set(actors) - set(INVESTOR_COLUMNS)
    if unknown:
        raise ValueError(f"모르는 주체 칸: {sorted(unknown)}")
    return {"code": code, "date": date, "close": close, "flu_rt": flu_rt, "acc_trde_qty": acc_trde_qty,
            **{c: actors.get(c) for c in INVESTOR_COLUMNS}, "source": source}


def sd_tuple(row: dict[str, Any]) -> tuple[Any, ...]:
    """수급 행 dict → ``write.upsert_supply_demand`` 튜플(:data:`SD_FIELDS` 순서).

    Args:
        row: 수급 행(:func:`sd_row`).

    Returns:
        :data:`SD_FIELDS` 순서의 값 튜플.

    Raises:
        KeyError: ``row`` 에 :data:`SD_FIELDS` 의 키가 빠졌을 때.
    """
    return tuple(row[k] for k in SD_FIELDS)


def opt_int(s: object) -> "int | None":
    """숫자(문자열이어도) → int. 빈 값·못 읽는 값은 ``None``(모름) — 0 으로 채우지 않는다(키움 ``fetch.to_int`` 와 다르다).

    Args:
        s: 응답의 값(숫자, ``","``·``"+"`` 가 붙은 문자열, None 등).

    Returns:
        정수. 빈 값·bool·못 읽는 값이면 None.
    """
    if isinstance(s, bool):
        return None
    if isinstance(s, (int, float)):
        return int(s)
    text = str(s if s is not None else "").replace(",", "").replace("+", "").strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def iso8(d: str) -> str:
    """``YYYYMMDD`` → ``YYYY-MM-DD``.

    Args:
        d: ``YYYYMMDD`` 날짜.

    Returns:
        ``YYYY-MM-DD`` 날짜.
    """
    return f"{d[:4]}-{d[4:6]}-{d[6:]}"


def day_before(d: str) -> str:
    """``YYYYMMDD`` 의 앞 달력일(``YYYYMMDD``).

    Args:
        d: ``YYYYMMDD`` 날짜.

    Returns:
        하루 앞 달력일(``YYYYMMDD``).
    """
    return (date(int(d[:4]), int(d[4:6]), int(d[6:])) - timedelta(days=1)).strftime("%Y%m%d")


#: ``fetch(anchor YYYYMMDD, cont) -> (행들, 그 행들의 날짜 YYYYMMDD, 다음 연속조회 상태 또는 None)``.
PageFetch = Callable[[str, Any], "tuple[list[dict], list[str], Any]"]


def walk_back(fetch: PageFetch, start: str, end: str, *, days: "int | None", rows_per_page: int,
              info: "dict[str, Any] | None" = None) -> list[dict[str, Any]]:
    """일별 행을 ``end`` 부터 과거로 ``start``(YYYY-MM-DD)까지 잇는다 — 한 응답의 행 수를 모르는 증권사용.

    두 길: 서버가 연속조회 상태(``cont``)를 주면 그것으로 다음 쪽을, 아니면 받은 가장 오래된 날의 앞 달력일로 기준일을 옮긴다.
    멈춤: ``start`` 에 닿았다 · 빈 쪽 · 더 오래된 날이 안 온다(이력 끝 — 신규 상장). 쪽 상한은 ``days`` 를
    ``rows_per_page`` 로 나눈 것 + 2 이고, 거기서 멈추면 ``info["more"]`` 가 참(잘림)이다.

    Args:
        fetch: 쪽 하나를 받는 함수(:data:`PageFetch`).
        start: 첫날(YYYY-MM-DD).
        end: 끝날(YYYY-MM-DD).
        days: 구간의 거래일 수. None 이면 달력일 수로 쪽 상한을 잡는다.
        rows_per_page: 한 쪽의 행 수(쪽 상한 계산용).
        info: 주면 ``pages``(받은 쪽 수)·``more``(잘림)를 채운다.

    Returns:
        받은 행을 받은 순서대로 이은 목록(``start`` 앞의 행이 섞일 수 있다).
    """
    need = days if days is not None else (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    max_pages = math.ceil(need / rows_per_page) + 2
    start8, anchor, cont = start.replace("-", ""), end.replace("-", ""), None
    got: list[dict] = []
    oldest: "str | None" = None
    more = False
    page = 0
    for page in range(1, max_pages + 1):
        rows, dts, nxt = fetch(anchor, cont)
        got.extend(rows)
        dts = sorted(d for d in dts if len(d) == 8 and d.isdigit())
        if not dts or dts[0] <= start8 or (oldest is not None and dts[0] >= oldest):
            break
        oldest = dts[0]
        if page == max_pages:
            more = True
            break
        if nxt is not None:
            cont = nxt
        else:
            cont, anchor = None, day_before(oldest)
    if info is not None:
        info.update(pages=page, more=more)
    return got
