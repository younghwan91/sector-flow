"""리포트 페이로드(``payload.json``)의 모양 — 최상위 키와 ``today`` 블록을 ``TypedDict`` 로 못 박는다.

**주석(annotation)일 뿐이다.** 실행 중에 검사하지 않는다 — 생산 경로에 검증을 더하면 그 자체가 동작 변경이다.
모양이 코드와 어긋나지 않게 하는 것은 ``tests/test_schema.py`` 다: 합성 종목 표로 :func:`build_payload` 를 돌려 나온 키가
여기 필수 키와 같은지, ``main`` 이 뒤에 붙이는 키가 여기 선택 키에 있는지 본다.

깊은 칸(섹터 × 주체 배열, 종목 창 집계, 연속·들고 남 블록)은 ``dict[str, Any]`` 로 둔다. 그 안의 정의는
``docs/formulas.md`` 와 각 생산 함수의 docstring 이 정본이다. 여기 적는 것은 "어떤 키가 늘 있고 어떤 키가 조건부인가" 다.

생산자: ``scripts/sector_flow.py`` (``build_payload`` → 필수, ``main`` → 선택, ``build_flows_payload`` → 수급만),
``src/sectorflow/demo.py``(``demo``), ``scripts/krx_truth.py``(``today.krx_truth``).
소비자: 화면(``src/sectorflow/tui/``), 수치표·검증기·다이제스트·검증 페이지(``scripts/``), 웹 템플릿.

새 의존성은 없다(``typing.TypedDict``) — 실행 검증이 필요해지면 그때 따로 정한다(설계 문서 참고).
"""
from typing import Any, TypedDict

#: ``{시장: {섹터: {키: 거래일별 값}}}`` — ``flows``·``detail``·``ret``·``retw``.
MarketSectorSeries = dict[str, dict[str, dict[str, list[float]]]]


class MarketToday(TypedDict):
    """``today.market[시장]`` — 시장 합계 하루 값(``sector_flow.today_block``).

    ``approx_gap`` 은 ``market_context`` 가 DB 연결이 있을 때만 붙인다(아래 :class:`MarketTodayFull`).
    """

    net: dict[str, dict[str, Any]]
    tv: float
    ret: dict[str, float | None]
    series: dict[str, list[float]]


class MarketTodayFull(MarketToday, total=False):
    """:class:`MarketToday` + ``market_context`` 가 붙이는 키."""

    approx_gap: dict[str, Any] | None


class RecentBlock(TypedDict):
    """``today.recent`` — 섹터를 누르면 보이는 최근 일별 순매수."""

    days: int
    dates: list[str]
    actors: list[str]
    sectors: dict[str, dict[str, dict[str, list[float]]]]


class _TodayRequired(TypedDict):
    """``build_payload`` 가 늘 싣는 ``today`` 키."""

    date: str
    lookback: int
    min_live: float
    actors: dict[str, str]
    sectors: dict[str, dict[str, dict[str, Any]]]
    market: dict[str, MarketTodayFull]
    recent: RecentBlock
    streaks: dict[str, Any]
    day_change: dict[str, Any]
    concentration: dict[str, Any]


class TodayBlock(_TodayRequired, total=False):
    """``payload["today"]`` — 기준일 하루의 사실. 선택 키는 DB 연결(``market_context``)·네이버 대조가 있을 때만."""

    krx_index: dict[str, dict[str, Any]]
    approx_gap_warn: float
    block_suspects: dict[str, Any]
    krx_truth: dict[str, Any]


class _FlowCore(TypedDict):
    """수급 지도까지 서는 몫 — 전체 페이로드와 수급만 페이로드가 같이 싣는다(``sector_flow.flow_blocks``·``name_block``)."""

    dates: list[str]
    sectors: list[str]
    markets: list[str]
    n_by_sector: dict[str, dict[str, int]]
    flows: MarketSectorSeries
    detail: MarketSectorSeries
    detail_labels: dict[str, str]
    names: dict[str, dict[str, Any]]
    n_names: int


class _PayloadRequired(_FlowCore):
    """``build_payload`` 가 늘 싣는 최상위 키."""

    ret: MarketSectorSeries
    retw: MarketSectorSeries
    iret: dict[str, Any]
    cap: dict[str, dict[str, float]]
    cap_by_month: dict[str, dict[str, dict[str, float]]]
    finalized: bool
    today: TodayBlock


class Payload(_PayloadRequired, total=False):
    """``payload.json`` — 리포트 한 장의 데이터. 선택 키는 ``sector_flow.main``·데모가 조건에 따라 붙인다.

    ``final``·``final_diff*`` 은 확정 모드, ``rebuilt``·``finalize_unverified`` 는 재구성, ``demo`` 는 합성 데모에서만 있다.
    """

    sector_override: dict[str, Any]
    change: dict[str, Any] | None
    change_reason: str | None
    final: bool
    final_diff: dict[str, Any] | None
    final_diff_reason: str | None
    revision_stats: dict[str, Any]
    rebuilt: bool
    finalize_unverified: bool
    demo: bool


class FlowsOnlyPayload(_FlowCore):
    """수급만 페이로드(``sector_flow.py --flows-only``) — 키는 ``sector_flow.FLOWS_ONLY_KEYS`` 와 같다."""

    flows_only: bool
    sector_source: dict[str, int] | None
    venue: str | None
    capability: dict[str, Any] | None
