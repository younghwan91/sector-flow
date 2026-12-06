"""앱키 로드와 로그 마스킹 — 키·토큰이 화면·로그에 남지 않게.

변수 이름은 quant-airflow ``collectors/config.py`` 의 ``load_keys`` 규약(``KIWOOM_APP_KEY``·
``KIWOOM_APP_SECRET``)을 그대로 쓴다. 환경변수가 먼저, 없으면 ``.env`` 파일(값은 읽기만 하고 찍지 않는다).
OS 키체인은 Phase 2(Windows) 몫이다. DART 키(선택)는 ``DART_API_KEY``.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

KEY_ENV = "KIWOOM_APP_KEY"
SECRET_ENV = "KIWOOM_APP_SECRET"
#: OpenDART 인증키(선택 — 주식수 이력). quant-airflow 와 같은 이름.
DART_ENV = "DART_API_KEY"


class MissingKeys(RuntimeError):
    """앱키나 시크릿이 없다 — 메시지에 값은 싣지 않는다."""


def _from_env_file(env_path: "str | Path | None", names: tuple[str, ...]) -> dict[str, str]:
    """``.env`` 형식 파일에서 ``names`` 의 값만(찍지 않는다).

    Args:
        env_path: ``.env`` 형식 파일 경로. 비었거나 파일이 없으면 빈 사전을 돌려준다.
        names: 읽을 변수 이름들. 같은 이름이 여러 번 나오면 처음 값만 쓴다.

    Returns:
        이름 → 값(따옴표를 벗긴 문자열) 사전.
    """
    out: dict[str, str] = {}
    if not env_path or not Path(env_path).exists():
        return out
    for line in Path(env_path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, value = line.split("=", 1)
        if name.strip() in names and name.strip() not in out:
            out[name.strip()] = value.strip().strip('"').strip("'")
    return out


def load_pair(env_path: "str | Path | None", key_env: str, secret_env: str) -> tuple[str, str]:
    """``(key, secret)`` — 환경변수 ``key_env``·``secret_env`` → ``env_path``(.env 형식) 순서로 찾는다. 증권사 어댑터마다 이름이 다르다.

    Args:
        env_path: 환경변수에 없을 때 읽을 ``.env`` 형식 파일 경로.
        key_env: 앱키 변수 이름.
        secret_env: 시크릿 변수 이름.

    Returns:
        ``(key, secret)`` 문자열 쌍.

    Raises:
        MissingKeys: 둘 중 하나라도 어디에도 없을 때. 메시지에 값은 싣지 않는다.
    """
    key = os.environ.get(key_env, "")
    secret = os.environ.get(secret_env, "")
    if not key or not secret:
        f = _from_env_file(env_path, (key_env, secret_env))
        key, secret = key or f.get(key_env, ""), secret or f.get(secret_env, "")
    if not key or not secret:
        raise MissingKeys(f"{key_env} / {secret_env} 가 환경변수나 .env 에 없다.")
    return key, secret


def load_keys(env_path: "str | Path | None" = None) -> tuple[str, str]:
    """키움 ``(app_key, app_secret)``. 환경변수 → ``env_path``(.env 형식) 순서로 찾는다.

    Args:
        env_path: 환경변수에 없을 때 읽을 ``.env`` 형식 파일 경로.

    Returns:
        ``(app_key, app_secret)`` 문자열 쌍.

    Raises:
        MissingKeys: ``KIWOOM_APP_KEY``·``KIWOOM_APP_SECRET`` 중 하나라도 없을 때.
    """
    return load_pair(env_path, KEY_ENV, SECRET_ENV)


def load_dart_key(env_path: "str | Path | None" = None) -> str:
    """OpenDART 인증키. 환경변수 ``DART_API_KEY`` → ``env_path``. 없으면 :class:`MissingKeys`.

    Args:
        env_path: 환경변수에 없을 때 읽을 ``.env`` 형식 파일 경로.

    Returns:
        OpenDART 인증키 문자열.

    Raises:
        MissingKeys: 환경변수와 파일 어디에도 키가 없을 때.
    """
    key = os.environ.get(DART_ENV, "") or _from_env_file(env_path, (DART_ENV,)).get(DART_ENV, "")
    if not key:
        raise MissingKeys(f"{DART_ENV} 가 환경변수나 .env 에 없다(OpenDART 가입으로 무료 발급).")
    return key


_BEARER = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-+/=]+")
_JSON_SECRET = re.compile(r"""(?i)(["']?(?:token|appkey|appsecret|client_secret|secretkey|app_key|app_secret|authorization|crtfc_key)["']?"""
                          r"""\s*[:=]\s*["']?)[^"',\s}&]+""")


def mask(text: object, *secrets: str) -> str:
    """로그로 보내기 전 토큰·키 모양과 넘겨받은 비밀값을 가린다.

    Args:
        text: 가릴 대상. ``str()`` 로 바꿔 쓴다.
        *secrets: 그대로 ``***`` 로 바꿀 비밀값들. 빈 문자열은 건너뛴다.

    Returns:
        비밀값·Bearer 토큰·키 모양 JSON 값을 ``***`` 로 바꾼 문자열.
    """
    out = str(text)
    for s in secrets:
        if s:
            out = out.replace(s, "***")
    out = _BEARER.sub(r"\1***", out)
    return _JSON_SECRET.sub(r"\1***", out)
