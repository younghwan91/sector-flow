"""DB증권 OPEN API 어댑터 — ``DAYSTOCKTJJ`` 일별종목별투자자조회. **미검증, 기관계만.**

조사 ``docs/byo/brokers.md`` §2.5·§4. 응답 모양은 포털 API 메타와 공식 샘플 저장소(``DBsecurities/dbsec-open-api``)의 필드 이름표를
보고 손으로 쓴 최소 표본으로 시험했다(``tests/test_collect_db_nh.py``). 실제 키로 대조하기 전까지 ``verified=False``.

- **주체가 셋뿐이다**: 개인(``Prsn``)·외국인(``FrgnReg`` — 등록외국인)·기관계(``Orgn``) 매수·매도 수량 → 순매수 = 매수 − 매도.
  기관 세부·기타법인·국가는 없다 → **NULL**(0 이 아니다). 기타법인을 잔여(−(개인+외국인+기관))로 메우지 않는다 — 잔여에는 미등록외국인·
  국가·기타법인이 섞이고 네 주체 합 ≈ 0 가정이 깨진다(§4).
- 토큰: ``POST /oauth2/token``(폼: ``appkey``·``appsecretkey``·``grant_type=client_credentials``·``scope=oob``).
- 수급: ``POST /api/v1/quote/kr-stock/inquiry/daily-investor``, 본문 ``In`` = ``InputCondMrktDivCode=J``(KRX 단독)·``InputIscd1``·
  ``InputDate1``~``InputDate2``(시작·끝으로 읽었다 — 순서 미확인). 응답 ``Out`` 이 일별 행. 머리 ``cont_yn: Y``(+``cont_key``)면
  다음 쪽, 아니면 ``InputDate2`` 를 받은 가장 오래된 날의 앞날로 옮긴다.
- 종목 목록: ``JCODES``(``/api/v1/quote/kr-stock/inquiry/stock-ticker``, ``J``) — ``MrktClsCode`` 4 코스피·1 코스닥, 업종 칸이 없어
  섹터는 저장된 것을 둔다.
- 상한: DAYSTOCKTJJ 초당 2건(포털 ``ThroughputQuotaRule``), JCODES 3건 — 합쳐 초당 2건.
"""

from __future__ import annotations

import time
from collections import Counter
from typing import Any, Callable

from .. import fetch
from ..auth import load_pair
from .base import VENUE_KRX, Capability, Settings, iso8, opt_int, sd_row, walk_back
from .http import BrokerAuthError, BrokerError, HttpSession

NAME = "db"
PROD_URL = "https://openapi.dbsec.co.kr:8443"
TOKEN_PATH = "/oauth2/token"
FLOW_PATH, FLOW_TR = "/api/v1/quote/kr-stock/inquiry/daily-investor", "DAYSTOCKTJJ"
LIST_PATH, LIST_TR = "/api/v1/quote/kr-stock/inquiry/stock-ticker", "JCODES"
ALLOWED = frozenset({("POST", TOKEN_PATH), ("POST", FLOW_PATH), ("POST", LIST_PATH)})
KEY_ENV, SECRET_ENV = "DB_APP_KEY", "DB_APP_SECRET"
MARKET_DIV = "J"
LIMITS: tuple[tuple[int, float], ...] = ((2, 1.0),)
DEFAULT_RATE = 2.0
PAGE_ROWS_GUESS = 20
MARKETS = {"4": "거래소", "1": "코스닥"}

#: sector-flow 칸 ← (매수 수량, 매도 수량). 이 셋 밖의 칸은 NULL.
FIELDS: dict[str, tuple[str, str]] = {
    "individual": ("PrsnShnuVol", "PrsnSelnVol"),
    "foreign_": ("FrgnRegShnuVol", "FrgnRegSelnVol"),
    "institution": ("OrgnShnuVol", "OrgnSelnVol"),
}

CAPABILITY = Capability(
    actors=frozenset(FIELDS),
    venue=VENUE_KRX,
    verified=False,
    terms_note="DB증권: 약관을 확인하지 못했다(포털 세션 필요) — 받은 시세는 본인만 쓴다 · 주체는 개인·외국인(등록)·기관계 셋뿐.",
)


def _net(r: dict[str, Any], keys: tuple[str, str]) -> "int | None":
    """순매수 수량 = 매수 − 매도.

    Args:
        r: ``Out`` 행 하나.
        keys: (매수 수량 키, 매도 수량 키).

    Returns:
        순매수 수량(주). 둘 중 하나라도 비면 None.
    """
    buy, sell = opt_int(r.get(keys[0])), opt_int(r.get(keys[1]))
    return None if buy is None or sell is None else buy - sell


def flow_rows(code: str, rows: list[dict[str, Any]], start: str, end: str) -> list[dict[str, Any]]:
    """``Out`` 행 → 수급 행(``start``~``end``). 순매수 = 매수 − 매도, 둘 중 하나라도 비면 NULL.

    Args:
        code: 6자리 종목코드.
        rows: DB증권 응답 ``Out`` 행들.
        start: 첫날(YYYY-MM-DD).
        end: 끝날(YYYY-MM-DD).

    Returns:
        날짜 내림차순 수급 행 목록. 같은 날이 두 번 오면 처음 것.
    """
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        dt = str(r.get("Date", "")).strip()
        if len(dt) != 8 or not dt.isdigit():
            continue
        d = iso8(dt)
        if not (start <= d <= end) or d in out:
            continue
        close = opt_int(r.get("Prpr"))
        out[d] = sd_row(code, d, close=abs(close) if close is not None else None, flu_rt=None,
                        acc_trde_qty=opt_int(r.get("AcmlVol")),
                        actors={col: _net(r, keys) for col, keys in FIELDS.items()}, source=NAME)
    return [out[d] for d in sorted(out, reverse=True)]


class DbBroker:
    """DB증권 REST 세션 하나(토큰 하나).

    Attributes:
        name: 어댑터 이름 ``"db"``.
        capability: :data:`CAPABILITY`.
        list_label: 종목 목록 TR(:data:`LIST_TR`).
        flow_label: 수급 TR(:data:`FLOW_TR`).
        lists_stocks: 전 종목 목록을 준다(True).
        http: 전송 회계를 맡은 HTTP 세션.
    """

    name = NAME
    capability = CAPABILITY
    list_label = LIST_TR
    flow_label = FLOW_TR
    lists_stocks = True

    def __init__(self, app_key: str, app_secret: str, http: HttpSession, *,
                 wall: "Callable[[], float] | None" = None) -> None:
        """어댑터를 만든다. 토큰은 첫 요청 때 받는다.

        Args:
            app_key: 앱키.
            app_secret: 앱 시크릿.
            http: HTTP 세션.
            wall: 벽시계(epoch 초). None 이면 ``time.time``.
        """
        self._key, self._secret, self.http = app_key, app_secret, http
        self._wall = wall or time.time
        self._token: "str | None" = None
        self._expires: "float | None" = None

    def __repr__(self) -> str:
        """키·토큰 없이 요청 수만 적는다.

        Returns:
            ``DbBroker(calls=<수>)``.
        """
        return f"DbBroker(calls={self.total_calls})"

    @property
    def calls(self) -> Counter[str]:
        """요청 칸 이름별 요청 수.

        Returns:
            HTTP 세션의 ``calls``.
        """
        return self.http.calls

    @property
    def retries(self) -> Counter[str]:
        """요청 칸 이름별 재시도 수.

        Returns:
            HTTP 세션의 ``retries``.
        """
        return self.http.retries

    @property
    def reissues(self) -> int:
        """토큰을 다시 받은 횟수.

        Returns:
            HTTP 세션의 ``reissues``.
        """
        return self.http.reissues

    @property
    def total_calls(self) -> int:
        """이 세션의 요청 수 합(토큰 발급 포함).

        Returns:
            HTTP 세션의 ``total_calls``.
        """
        return self.http.total_calls

    def _issue(self) -> None:
        """토큰을 폼 본문으로 받아 두고 메시지에서 가리며 만료 시각(``expires_in``)을 적는다.

        Raises:
            BrokerAuthError: 발급 응답이 200 이 아니거나 토큰이 없을 때.
        """
        status, _, data = self.http.send(
            "POST", TOKEN_PATH, {"content-type": "application/x-www-form-urlencoded"},
            {"grant_type": "client_credentials", "appkey": self._key, "appsecretkey": self._secret, "scope": "oob"},
            what="token", idempotent=False)
        token = data.get("access_token")
        if status != 200 or not token:
            raise BrokerAuthError(NAME, "token", data.get("rsp_cd") or status,
                                  self.http.masked(data.get("rsp_msg") or data.get("error_description") or "토큰 발급 실패"))
        self._token = token
        self.http.hide(token)
        try:
            self._expires = self._wall() + float(data["expires_in"])
        except (KeyError, TypeError, ValueError):
            self._expires = None

    def _post(self, path: str, tr: str, body: dict[str, Any],
              cont: "str | None" = None) -> "tuple[dict[str, Any], dict[str, str]]":
        """TR 한 번 — 토큰이 없거나 만료 5분 전이면 먼저 받고, 401 이면 한 번 다시 받아 되풀이한다.

        Args:
            path: 요청 경로.
            tr: TR 이름(원장의 요청 칸 이름).
            body: JSON 본문.
            cont: 연속조회 키(``cont_key``). None 이면 첫 쪽.

        Returns:
            (응답 본문, 응답 머리).

        Raises:
            BrokerAuthError: 토큰 발급이 실패하거나, 한 번 다시 받은 토큰도 401 일 때.
            BrokerError: 응답이 200 이 아닐 때.
        """
        refreshed = False
        while True:
            if self._token is None or (self._expires is not None and self._wall() >= self._expires - 300):
                self._issue()
            headers = {"content-type": "application/json; charset=utf-8", "authorization": f"Bearer {self._token}",
                       "cont_yn": "Y" if cont else "N", "cont_key": cont or ""}
            status, rh, data = self.http.send("POST", path, headers, body, what=tr,
                                              rate_limited=lambda st, d: st == 429)
            if status == 401 and not refreshed and self.http.reissues < 1:
                refreshed = True
                self.http.reissues += 1
                self._token = None
                continue
            if status == 401:   # 다시 받은 토큰도 거절 — 다음 종목도 같다
                raise BrokerAuthError(NAME, tr, data.get("rsp_cd") or status, self.http.masked(data.get("rsp_msg", "")))
            if status != 200:
                raise BrokerError(NAME, tr, data.get("rsp_cd") or status, self.http.masked(data.get("rsp_msg", "")))
            return data, rh

    @staticmethod
    def _more(rh: dict[str, str]) -> "str | None":
        """응답 머리의 다음 연속조회 키.

        Args:
            rh: 응답 머리.

        Returns:
            ``cont_yn`` 이 ``Y`` 면 ``cont_key``(비면 None), 아니면 None.
        """
        if str(rh.get("cont_yn", "")).upper() != "Y":
            return None
        return rh.get("cont_key", "") or None

    def universe(self) -> list[dict[str, Any]]:
        """``JCODES`` → 거래소·코스닥 보통주. 섹터는 주지 않는다.

        Returns:
            ``stocks`` 행 목록(``sector`` 빈 값).

        Raises:
            TruncatedResponse: 20쪽에서도 연속조회가 끝나지 않았을 때.
            EmptyResponse: 보통주가 0개일 때.
            BrokerError: 응답 오류일 때.
        """
        rows: list[dict[str, Any]] = []
        cont = None
        for _ in range(20):
            data, rh = self._post(LIST_PATH, LIST_TR, {"In": {"InputCondMrktDivCode": MARKET_DIV}}, cont)
            rows.extend(data.get("Out") or [])
            cont = self._more(rh)
            if cont is None:
                break
        else:
            raise fetch.TruncatedResponse(f"{LIST_TR}: 20쪽에서 잘렸다({len(rows)}행)")
        out = []
        for r in rows:
            code, market = str(r.get("Iscd", "")).strip(), MARKETS.get(str(r.get("MrktClsCode", "")).strip())
            s = {"code": code, "name": str(r.get("KorIsnm", "")).strip(), "market": market or "", "sector": "",
                 "kind": "", "sector_source": None}
            if market and len(code) == 6 and code.isdigit() and fetch.is_common_stock(s):
                out.append(s)
        if not out:
            raise fetch.EmptyResponse(f"{LIST_TR}: 종목 0개")
        return out

    def investor_daily(self, code: str, start: str, end: str, *, days: "int | None" = None,
                       info: "dict[str, Any] | None" = None) -> list[dict[str, Any]]:
        """``DAYSTOCKTJJ`` 를 ``end`` 부터 과거로 ``start`` 까지 이어 받는다(:func:`.base.walk_back`).

        Args:
            code: 6자리 종목코드.
            start: 첫날(YYYY-MM-DD).
            end: 끝날(YYYY-MM-DD).
            days: 구간의 거래일 수 힌트.
            info: 주면 ``pages``·``more`` 를 채운다.

        Returns:
            날짜 내림차순 수급 행 목록(개인·외국인·기관계만, 나머지 칸 None).

        Raises:
            BrokerError: 응답 오류일 때.
        """
        def page(anchor: str, cont: "str | None") -> "tuple[list[dict[str, Any]], list[str], str | None]":
            """한 쪽 — ``start``~``anchor``.

            Args:
                anchor: 끝 기준일(YYYYMMDD).
                cont: 연속조회 키. None 이면 첫 쪽.

            Returns:
                (``Out`` 행, 그 날짜들, 다음 연속조회 키 또는 None).
            """
            body = {"In": {"InputCondMrktDivCode": MARKET_DIV, "InputIscd1": code,
                           "InputDate1": start.replace("-", ""), "InputDate2": anchor}}
            data, rh = self._post(FLOW_PATH, FLOW_TR, body, cont)
            rows = data.get("Out") or []
            rows = [rows] if isinstance(rows, dict) else rows
            return rows, [str(r.get("Date", "")) for r in rows], self._more(rh)

        rows = walk_back(page, start, end, days=days, rows_per_page=PAGE_ROWS_GUESS, info=info)
        return flow_rows(code, rows, start, end)


def make(s: Settings) -> DbBroker:
    """설정 → DB증권 어댑터.

    Args:
        s: 어댑터 설정. ``rate`` 는 초당 2건을 넘지 않게 자른다.

    Returns:
        DB증권 어댑터.

    Raises:
        MissingKeys: ``DB_APP_KEY``·``DB_APP_SECRET`` 가 없을 때.
    """
    key, secret = load_pair(s.env_file, KEY_ENV, SECRET_ENV)
    rate = DEFAULT_RATE if s.rate is None else min(s.rate, DEFAULT_RATE)
    http = HttpSession(NAME, PROD_URL, allowed=ALLOWED, limits=LIMITS, rate=rate, max_calls=s.max_calls,
                       guard=s.guard, notice=s.notice, transport=s.transport, secrets=(key, secret))
    return DbBroker(key, secret, http)
