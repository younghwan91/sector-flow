"""토스증권 Open API 어댑터 — 투자자별 매매동향(``/api/v1/stocks/{symbol}/investor-trading``). **미검증, KRX+NXT 통합.**

조사 ``docs/byo/brokers.md`` §2.4·§4. 응답 모양은 공개 OpenAPI 문서(``openapi.tossinvest.com/openapi-docs``)의 스키마·예시를 보고
손으로 쓴 최소 표본으로 시험했다(``tests/test_collect_toss.py``). 실제 키로 대조하기 전까지 ``verified=False``.

- **거래소 기준이 다르다.** 토스의 투자자별 거래량은 "KRX·NXT 통합 기준" 이고 거래소를 고를 수 없다. sector-flow 의 다른 어댑터·
  리포트는 KRX 단독이라 같은 날 숫자가 다르다 → ``venue="KRX+NXT"``, 페이로드·지도 표지는 ``basis.DATA_BASIS_INTEGRATED``,
  그리고 KRX 단독 행이 든 sqlite 에 섞어 넣지 않는다(``run._guard_venue`` 가 수집 전에 거부).
- **외국인은 등록외국인만**(미등록 미포함) — 키움 외국인과 기준이 다르다. 국가 칸이 없다(결측).
- 토큰: ``POST /oauth2/token``(폼: ``grant_type=client_credentials``·``client_id``·``client_secret``) → ``access_token``.
  client 당 유효 토큰이 하나라 재발급하면 앞 토큰이 무효가 된다 — 재발급 상한 1.
- 수급: ``count=100``, ``until``(YYYY-MM-DD, 포함) → ``result.records``(최신순)·``result.nextUntil``. 값은 ``netBuyVolume``(주) 문자열.
  당일 잠정 기록의 개인·기관 세부·기타법인은 ``null`` — 그대로 NULL(모름)이다.
- 대응(§4): 개인 ``individual`` · 외국인 ``foreigner`` · 기관 ``institution`` · 세부 ``breakdown``: 금융투자 ``financialInvestment`` ·
  보험 ``insurance`` · 투신 ``trust`` · 사모 ``privateEquityFund`` · 은행 ``bank`` · 연기금 ``pensionFund`` · 기타법인
  ``otherCorporation``. ``otherFinancialInstitution``(기타금융)은 11칸에 없다.
- **종가가 매매동향에 없다.** 수량 × 종가로 금액을 복원하므로 일봉(``/api/v1/candles``, ``interval=1d``, ``adjusted=false`` — 원 종가,
  키움 ``supply_demand.close`` 와 같은 뜻)을 따로 받아 날짜로 붙인다. 일봉이 없는 날은 종가 NULL. 일봉의 거래소 기준은 미확인.
- 종목 목록: ``/api/v1/stocks/all?market=KOSPI|KOSDAQ&securityType=STOCK&commonShare=true``. **토스 섹터는 쓰지 않는다** — 자체
  분류이고 한 종목이 여러 섹터에 든다(지금의 "한 종목 한 섹터" 합계와 맞지 않는다). 섹터는 저장된 것을 둔다.
- 상한: 그룹별 초당 — 매매동향 10, 일봉 20, 전 종목 1, 토큰 5. 기본은 보수적으로 합쳐 초당 5건. 허용 IP 등록이 필요하다(아니면 403).
"""

from __future__ import annotations

import math
import time
from collections import Counter
from typing import Any, Callable

from .. import fetch
from ..auth import load_pair
from .base import VENUE_KRX_NXT, Capability, Settings, opt_int, sd_row
from .http import BrokerAuthError, BrokerError, HttpSession

NAME = "toss"
PROD_URL = "https://openapi.tossinvest.com"
TOKEN_PATH = "/oauth2/token"
FLOW_PATH = "/api/v1/stocks/{symbol}/investor-trading"
CANDLE_PATH = "/api/v1/candles"
LIST_PATH = "/api/v1/stocks/all"
ALLOWED = frozenset({("POST", TOKEN_PATH), ("GET", FLOW_PATH), ("GET", CANDLE_PATH), ("GET", LIST_PATH)})
KEY_ENV, SECRET_ENV = "TOSS_CLIENT_ID", "TOSS_CLIENT_SECRET"
#: 공지된 그룹 상한 중 가장 낮은 수집 그룹(전 종목 1)은 두 번만 부른다 — 합계는 매매동향(10) 아래로 잡는다.
LIMITS: tuple[tuple[int, float], ...] = ((10, 1.0),)
DEFAULT_RATE = 5.0
FLOW_COUNT, CANDLE_COUNT = 100, 200
PAGE_ROWS_FLOOR = 20
MARKETS = {"KOSPI": "거래소", "KOSDAQ": "코스닥"}

#: sector-flow 칸 ← 토스 기록의 경로(투자자 키, 기관 세부 키).
FIELDS: dict[str, tuple[str, ...]] = {
    "individual": ("individual",),
    "foreign_": ("foreigner",),
    "institution": ("institution",),
    "fnnc_invt": ("institution", "breakdown", "financialInvestment"),
    "insrnc": ("institution", "breakdown", "insurance"),
    "invtrt": ("institution", "breakdown", "trust"),
    "bank": ("institution", "breakdown", "bank"),
    "penfnd_etc": ("institution", "breakdown", "pensionFund"),
    "samo_fund": ("institution", "breakdown", "privateEquityFund"),
    "etc_corp": ("otherCorporation",),
}

CAPABILITY = Capability(
    actors=frozenset(FIELDS),
    venue=VENUE_KRX_NXT,
    verified=False,
    terms_note=("토스증권: 받은 정보는 본인의 매매 목적에만, 비상업적이어도 제3자 배포 금지(FAQ 데이터 이용 정책) · "
                "수급은 KRX+NXT 통합, 외국인은 등록외국인만."),
)


def net(rec: dict[str, Any], path: tuple[str, ...]) -> "int | None":
    """기록에서 ``path`` 의 ``netBuyVolume`` — 중간이 ``null`` 이면 ``None``(모름).

    Args:
        rec: 매매동향 기록 하나.
        path: 투자자 키(와 기관 세부 키)의 경로.

    Returns:
        순매수 수량(주). 모르면 None.
    """
    cur = rec
    for k in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return opt_int(cur.get("netBuyVolume")) if isinstance(cur, dict) else None


def flow_rows(code: str, records: list[dict[str, Any]], candles: "dict[str, tuple[int | None, int | None]]",
              start: str, end: str) -> list[dict[str, Any]]:
    """매매동향 기록 + 날짜별 ``(원 종가, 거래량)`` → 수급 행(``start``~``end``).

    Args:
        code: 6자리 종목코드.
        records: 매매동향 기록(``result.records``).
        candles: 날짜(YYYY-MM-DD) → (원 종가, 거래량). 없는 날은 둘 다 None.
        start: 첫날(YYYY-MM-DD).
        end: 끝날(YYYY-MM-DD).

    Returns:
        날짜 내림차순 수급 행 목록. 같은 날이 두 번 오면 처음 것.
    """
    out: dict[str, dict[str, Any]] = {}
    for rec in records:
        d = str(rec.get("date", "")).strip()[:10]
        if not (start <= d <= end) or d in out:
            continue
        close, vol = candles.get(d, (None, None))
        out[d] = sd_row(code, d, close=abs(close) if close is not None else None, flu_rt=None, acc_trde_qty=vol,
                        actors={col: net(rec, path) for col, path in FIELDS.items()}, source=NAME)
    return [out[d] for d in sorted(out, reverse=True)]


class TossBroker:
    """토스 REST 세션 하나(토큰 하나).

    Attributes:
        name: 어댑터 이름 ``"toss"``.
        capability: :data:`CAPABILITY`.
        list_label: 원장의 종목 목록 요청 칸 이름.
        flow_label: 원장의 수급 요청 칸 이름.
        lists_stocks: 전 종목 목록을 준다(True).
        http: 전송 회계를 맡은 HTTP 세션.
    """

    name = NAME
    capability = CAPABILITY
    list_label = "stocks/all"
    flow_label = "investor-trading"
    lists_stocks = True

    def __init__(self, client_id: str, client_secret: str, http: HttpSession, *,
                 wall: "Callable[[], float] | None" = None) -> None:
        """어댑터를 만든다. 토큰은 첫 요청 때 받는다.

        Args:
            client_id: 클라이언트 ID.
            client_secret: 클라이언트 시크릿.
            http: HTTP 세션.
            wall: 벽시계(epoch 초). None 이면 ``time.time``.
        """
        self._id, self._secret, self.http = client_id, client_secret, http
        self._wall = wall or time.time
        self._token: "str | None" = None
        self._expires: "float | None" = None

    def __repr__(self) -> str:
        """키·토큰 없이 요청 수만 적는다.

        Returns:
            ``TossBroker(calls=<수>)``.
        """
        return f"TossBroker(calls={self.total_calls})"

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
            {"grant_type": "client_credentials", "client_id": self._id, "client_secret": self._secret}, what="token", idempotent=False)
        token = data.get("access_token")
        if status != 200 or not token:
            err = data.get("error") if isinstance(data.get("error"), dict) else {}
            raise BrokerAuthError(NAME, "token", err.get("code") or data.get("error") or status,
                                  self.http.masked(err.get("message") or data.get("error_description") or "토큰 발급 실패"))
        self._token = token
        self.http.hide(token)
        try:
            self._expires = self._wall() + float(data["expires_in"])
        except (KeyError, TypeError, ValueError):
            self._expires = None

    def _get(self, path: str, params: dict[str, Any], what: str) -> Any:
        """GET 한 번 — 토큰이 없거나 만료 5분 전이면 먼저 받고, 401 이면 한 번 다시 받아 되풀이한다.

        Args:
            path: 요청 경로(자리표시를 채운 것).
            params: 쿼리 인자.
            what: 원장의 요청 칸 이름.

        Returns:
            응답의 ``result``(경로에 따라 dict 또는 list).

        Raises:
            BrokerAuthError: 토큰 발급이 실패하거나, 한 번 다시 받은 토큰도 401 일 때.
            BrokerError: 응답이 200 이 아니거나 ``result`` 가 없을 때.
        """
        refreshed = False
        while True:
            if self._token is None or (self._expires is not None and self._wall() >= self._expires - 300):
                self._issue()
            status, _, data = self.http.send("GET", path, {"authorization": f"Bearer {self._token}"}, params,
                                             what=what, rate_limited=lambda st, d: st == 429)
            if status == 401 and not refreshed and self.http.reissues < 1:
                refreshed = True
                self.http.reissues += 1
                self._token = None
                continue
            if status == 401:   # 다시 받은 토큰도 거절 — 다음 종목도 같다
                err = data.get("error") if isinstance(data.get("error"), dict) else {}
                raise BrokerAuthError(NAME, what, err.get("code") or status, self.http.masked(err.get("message", "")))
            if status != 200 or "result" not in data:
                err = data.get("error") if isinstance(data.get("error"), dict) else {}
                raise BrokerError(NAME, what, err.get("code") or status, self.http.masked(err.get("message", "")))
            return data["result"]

    def universe(self) -> list[dict[str, Any]]:
        """``stocks/all`` 두 시장(코스피·코스닥) → 보통주. 토스 섹터는 쓰지 않는다.

        Returns:
            ``stocks`` 행 목록(``sector`` 빈 값).

        Raises:
            EmptyResponse: 한 시장이라도 종목이 0개일 때.
            BrokerError: 응답 오류일 때.
        """
        out: list[dict[str, Any]] = []
        for market, label in MARKETS.items():
            got = self._get(LIST_PATH, {"market": market, "status": "ACTIVE", "securityType": "STOCK",
                                        "commonShare": "true"}, self.list_label) or []
            rows = [{"code": str(r.get("symbol", "")).strip(), "name": str(r.get("name", "")).strip(), "market": label,
                     "sector": "", "kind": "", "sector_source": None} for r in got
                    if r.get("securityType") == "STOCK" and r.get("isCommonShare") is True]
            rows = [r for r in rows if fetch.is_common_stock(r)]
            if not rows:
                raise fetch.EmptyResponse(f"stocks/all {market}: 종목 0개")
            out.extend(rows)
        return out

    def _candles(self, code: str, start: str, end: str) -> "dict[str, tuple[int | None, int | None]]":
        """``start``~``end`` 의 원 종가 일봉 → ``{날짜: (종가, 거래량)}``. ``nextBefore`` 로 과거로 잇는다.

        Args:
            code: 6자리 종목코드.
            start: 첫날(YYYY-MM-DD).
            end: 끝날(YYYY-MM-DD).

        Returns:
            날짜(YYYY-MM-DD) → (원 종가, 거래량). 최대 50쪽까지 잇는다.

        Raises:
            BrokerError: 응답 오류일 때.
        """
        out: "dict[str, tuple[int | None, int | None]]" = {}
        before = f"{end}T23:59:59+09:00"
        for _ in range(50):
            got = self._get(CANDLE_PATH, {"symbol": code, "interval": "1d", "count": CANDLE_COUNT, "adjusted": "false",
                                          "before": before}, "candles")
            candles = got.get("candles") or []
            for c in candles:
                d = str(c.get("timestamp", ""))[:10]
                if start <= d <= end and d not in out:
                    out[d] = (opt_int(c.get("closePrice")), opt_int(c.get("volume")))
            oldest = min((str(c.get("timestamp", ""))[:10] for c in candles), default="")
            nxt = got.get("nextBefore")
            if not candles or not nxt or oldest <= start:
                break
            before = nxt
        return out

    def investor_daily(self, code: str, start: str, end: str, *, days: "int | None" = None,
                       info: "dict[str, Any] | None" = None) -> list[dict[str, Any]]:
        """매매동향을 ``end`` 부터 ``nextUntil`` 로 과거로 이어 받고, 그 구간의 원 종가 일봉을 붙인다.

        Args:
            code: 6자리 종목코드.
            start: 첫날(YYYY-MM-DD).
            end: 끝날(YYYY-MM-DD).
            days: 구간의 거래일 수 힌트. None 이면 400.
            info: 주면 ``pages``·``more`` 를 채운다.

        Returns:
            날짜 내림차순 수급 행 목록(KRX+NXT 통합).

        Raises:
            BrokerError: 응답 오류일 때.
        """
        records: list[dict[str, Any]] = []
        until, page, more = end, 0, False
        need = days if days is not None else 400
        # 한 쪽은 문서상 count(100)까지다 — 덜 오는 경우에 대비해 쪽 상한은 넉넉히(20행 가정) 둔다.
        max_pages = math.ceil(need / PAGE_ROWS_FLOOR) + 2
        for page in range(1, max_pages + 1):
            got = self._get(FLOW_PATH.replace("{symbol}", code), {"count": FLOW_COUNT, "until": until}, self.flow_label)
            recs = got.get("records") or []
            records.extend(recs)
            oldest = min((str(r.get("date", ""))[:10] for r in recs), default="")
            nxt = got.get("nextUntil")
            if not recs or not nxt or oldest <= start:
                break
            if page == max_pages:
                more = True
                break
            until = str(nxt)[:10]
        if info is not None:
            info.update(pages=page, more=more)
        dates = sorted({str(r.get("date", ""))[:10] for r in records if start <= str(r.get("date", ""))[:10] <= end})
        candles = self._candles(code, dates[0], dates[-1]) if dates else {}
        return flow_rows(code, records, candles, start, end)


def make(s: Settings) -> TossBroker:
    """설정 → 토스 어댑터.

    Args:
        s: 어댑터 설정. ``rate`` 는 초당 10건을 넘지 않게 자른다.

    Returns:
        토스 어댑터.

    Raises:
        MissingKeys: ``TOSS_CLIENT_ID``·``TOSS_CLIENT_SECRET`` 가 없을 때.
    """
    cid, secret = load_pair(s.env_file, KEY_ENV, SECRET_ENV)
    rate = DEFAULT_RATE if s.rate is None else min(s.rate, float(LIMITS[0][0]))
    http = HttpSession(NAME, PROD_URL, allowed=ALLOWED, limits=LIMITS, rate=rate, max_calls=s.max_calls,
                       guard=s.guard, notice=s.notice, transport=s.transport, secrets=(cid, secret))
    return TossBroker(cid, secret, http)

