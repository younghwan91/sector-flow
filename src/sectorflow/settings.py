"""환경변수로 정하는 설정 — 이름·해석 규칙·기본값을 한 곳에 적는다.

**읽는 시점은 그대로다.** 이 모듈은 import 할 때 환경을 읽지 않는다. 부르는 쪽이 전과 같은 자리(argparse 기본값을
정하는 줄, 함수 안)에서 :meth:`ReportSettings.from_env` 를 부른다. 검사가 import 뒤에 ``monkeypatch.setenv`` 를 하므로
모듈 수준에 캐시하면 안 된다(``tests/test_settings.py`` 가 본다).

**해석은 옛 호출부를 한 글자씩 옮긴 것이다.** 경로·문자열 값은 날것(``str | None``)으로 둔다 — 빈 문자열과 '정의 안 됨'
을 가르는 호출부가 있고(``KR_QUANT_AIRFLOW_LOGS``), 저장소 위치로 정하는 기본값은 이 모듈이 모른다. 그런 기본값은
부르는 쪽이 붙인다(아래 '부르는 쪽'). 켜고 끄는 값과 저장소와 무관한 기본값만 여기서 정한다.

변수 → 필드 · 해석 · 부르는 쪽(파이썬과 그 기본) · 같은 변수를 읽는 셸:

- ``KR_QUANT_DB`` → :attr:`ReportSettings.db` · 날것 · ``storage.db_default``(``or`` 로컬 sqlite — ``scripts/sector_flow.py``·
  ``scripts/freshness_check.py`` 가 이것을 쓴다), ``collect/equiv.py`` ``--dsn``·``scripts/sector_numbers.py`` ``--db``(``or ""``)
  · ``scripts/_env.sh``(있는지만), ``scripts/daily_report.sh`` 인라인 파이썬.
- ``KR_QUANT_REPORTS`` → :attr:`ReportSettings.reports` · 날것 · ``scripts/ops_ledger.py``·``scripts/freshness_check.py`` ``--root``
  (``or <저장소>/reports``) · ``scripts/daily_report.sh``(``${KR_QUANT_REPORTS:-$REPO/reports}``).
- ``KR_QUANT_AIRFLOW_LOGS`` → :attr:`ReportSettings.airflow_logs` · 날것, 빈 값 유지 · ``scripts/finalize_done.py`` ``--logs``
  (``None`` 일 때만 ``DEFAULT_LOGS``) · 없음.
- ``KR_QUANT_CODE_REV`` → :attr:`ReportSettings.code_rev` · 날것 · ``scripts/rebuild_history.py``(``or "?"``) · ``scripts/daily_report.sh``.
- ``KR_QUANT_KRX_TRUTH`` → :attr:`ReportSettings.krx_truth` · 정확히 ``"1"`` 일 때만 켜짐 · ``scripts/sector_flow.py``·
  ``scripts/krx_truth.py`` · 없음.
- ``KR_QUANT_KRX_TRUTH_SOURCE`` → :attr:`ReportSettings.krx_truth_source` · 없거나 비면 ``naver`` · ``scripts/krx_truth.py`` · 없음.
- ``SECTORFLOW_ENV_FILE`` → :attr:`CollectSettings.env_file` · 날것 · ``collect/run.py`` ``--env-file`` · 없음.
- ``SECTORFLOW_BUSY_FILE`` → :attr:`CollectSettings.busy_file` · 날것 · ``collect/run.py`` ``--busy-file`` · 없음.

셸만 읽는 변수(``KR_QUANT_REPORT_DAYS``·``KR_QUANT_FORCE``·``KR_QUANT_FINAL``·``KR_QUANT_ASOF``·``*_TIMEOUT`` 등)와 여기로
옮기지 않은 파이썬 읽기(증권사 키, 알림 통로, 메모리 상한, 검증기, 화면)는 설계
``docs/superpowers/specs/2026-12-07-typed-configs-and-schemas.md`` 에 이유와 같이 적었다. 전체 목록은 ``ARCHITECTURE.md`` §4.4.

새 의존성은 없다(표준 라이브러리 ``dataclasses`` 만) — pydantic 을 들이면 잠금 파일과 설치본이 같이 커진다.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field

#: ``KR_QUANT_KRX_TRUTH_SOURCE`` 가 없거나 빌 때의 대조 출처(``scripts/krx_truth.py``).
DEFAULT_KRX_TRUTH_SOURCE = "naver"


def _environ(environ: Mapping[str, str] | None) -> Mapping[str, str]:
    """읽을 환경 — ``None`` 이면 **부르는 순간의** ``os.environ``.

    Args:
        environ: 명시한 환경(검사·``krx_truth.attach(env=…)``). ``None`` 이면 프로세스 환경.

    Returns:
        값을 읽을 mapping.
    """
    return os.environ if environ is None else environ


@dataclass(frozen=True)
class ReportSettings:
    """리포트 배치·운영 스크립트가 환경에서 읽는 값.

    Attributes:
        db: ``KR_QUANT_DB`` 날것(접속 문자열 또는 sqlite 경로). 정의 안 됐으면 ``None``. 암호가 들 수 있어 ``repr`` 에 안 싣는다.
        reports: ``KR_QUANT_REPORTS`` 날것(리포트 루트).
        airflow_logs: ``KR_QUANT_AIRFLOW_LOGS`` 날것 — 빈 문자열도 그대로 둔다(``finalize_done`` 이 ``None`` 일 때만 기본을 쓴다).
        code_rev: ``KR_QUANT_CODE_REV`` 날것(재구성 리허설이 적는 커밋).
        krx_truth: ``KR_QUANT_KRX_TRUTH`` 가 정확히 ``"1"`` 인가. ``0``·빈 값·``true`` 는 꺼짐(소유자 승인 전 호출을 막는다).
        krx_truth_source: ``KR_QUANT_KRX_TRUTH_SOURCE``, 없거나 비었으면 :data:`DEFAULT_KRX_TRUTH_SOURCE`.
    """

    db: str | None = field(default=None, repr=False)
    reports: str | None = None
    airflow_logs: str | None = None
    code_rev: str | None = None
    krx_truth: bool = False
    krx_truth_source: str = DEFAULT_KRX_TRUTH_SOURCE

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ReportSettings:
        """환경을 지금 읽어 설정을 짓는다 — 옛 호출부와 같은 해석이다(모듈 머리말의 표).

        Args:
            environ: 읽을 환경. ``None`` 이면 부르는 순간의 ``os.environ``.

        Returns:
            읽은 값으로 지은 설정.
        """
        env = _environ(environ)
        return cls(
            db=env.get("KR_QUANT_DB"),
            reports=env.get("KR_QUANT_REPORTS"),
            airflow_logs=env.get("KR_QUANT_AIRFLOW_LOGS"),
            code_rev=env.get("KR_QUANT_CODE_REV"),
            krx_truth=env.get("KR_QUANT_KRX_TRUTH") == "1",
            krx_truth_source=env.get("KR_QUANT_KRX_TRUTH_SOURCE") or DEFAULT_KRX_TRUTH_SOURCE,
        )


@dataclass(frozen=True)
class CollectSettings:
    """BYO 수집기(``sector-flow-collect``)가 환경에서 읽는 기본값. 키 자체는 여기 없다(``collect/auth.py`` 가 쓰는 자리에서 읽는다).

    Attributes:
        env_file: ``SECTORFLOW_ENV_FILE`` 날것 — ``--env-file`` 기본값.
        busy_file: ``SECTORFLOW_BUSY_FILE`` 날것 — ``--busy-file`` 기본값.
    """

    env_file: str | None = None
    busy_file: str | None = None

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> CollectSettings:
        """환경을 지금 읽어 설정을 짓는다.

        Args:
            environ: 읽을 환경. ``None`` 이면 부르는 순간의 ``os.environ``.

        Returns:
            읽은 값으로 지은 설정.
        """
        env = _environ(environ)
        return cls(
            env_file=env.get("SECTORFLOW_ENV_FILE"),
            busy_file=env.get("SECTORFLOW_BUSY_FILE"),
        )
