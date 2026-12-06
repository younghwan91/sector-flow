# _env.sh — daily_report.sh·freshness_check.sh 가 `source` 하는 공용 머리말. 혼자 돌리지 않는다.
#
# 부르는 쪽이 REPO 를 정해 둔다. 여기서 정하는 것: UV·UVR(`uv run` 명령 배열), ENV_FILE(불러 쓴 .env)과
# 그 안의 변수(KR_QUANT_DB·ALERT_WEBHOOK_URL 등). 실패하면 이유를 찍고 부른 스크립트째 끝낸다.

# 크론의 PATH 에는 ~/.local/bin 이 없다 — PATH 에 없으면 uv 기본 설치 자리를 본다.
UV="${KR_QUANT_UV:-$(command -v uv || echo "$HOME/.local/bin/uv")}"
if ! command -v "$UV" >/dev/null 2>&1; then
  echo "[$(date '+%F %T')] uv 를 찾지 못했다($UV) — 설치하거나 KR_QUANT_UV 로 경로를 지정하라: https://docs.astral.sh/uv/" >&2
  exit 127
fi
# ⚠️ extra 를 명시한다. `uv run` 은 기본 의존성만 맞추므로, 누가 `uv sync --extra dev`
# 를 돌리면 psycopg2(pg extra)가 사라지고 이 배치가 조용히 죽는다 — 실제로 그렇게
# 한 번 빠졌다. 여기서 못박아 두면 실행 시점에 항상 복원된다.
UVR=("$UV" run --quiet --extra pg)

# 접속정보의 사본을 레포마다 두지 않는다 — 없으면 kr_quant 의 정본(quant-airflow/.env)을 불러 쓴다.
ENV_FILE="$REPO/.env"
[ -f "$ENV_FILE" ] || ENV_FILE="$REPO/../quant-airflow/.env"
# 워크트리(~/orca/workspaces/...)에는 옆자리 quant-airflow 가 없다.
[ -f "$ENV_FILE" ] || ENV_FILE="$HOME/git/quant-airflow/.env"
if [ -f "$ENV_FILE" ]; then
  # **부르는 쪽 값이 이긴다.** `set -a; . .env` 는 파일 안의 대입을 그대로 실행해, 명령 앞에 붙인 같은 이름(크론 줄의
  # KR_QUANT_FINAL=1, 시험 DB 를 가리킨 KR_QUANT_DB=…)을 경고 없이 덮었다(#127). 그래서 .env 가 대입하는 이름 가운데 이미
  # 값이 있던 것을 적어 두고, 불러온 뒤 달라졌으면 되돌린다. .env 에만 있는 변수는 그대로 들어온다. 빈 값은 정하지 않은
  # 것으로 본다(이 배치는 변수를 늘 `${X:-}` 로 읽는다). 되돌린 이름만 stderr 에 적는다 — 값은 접속 문자열일 수 있어 안 찍는다.
  _sf_keep=()
  for _sf_k in $(sed -nE 's/^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=.*/\2/p' "$ENV_FILE" | sort -u); do
    if [ -n "${!_sf_k:-}" ]; then _sf_keep+=("$_sf_k=${!_sf_k}"); fi
  done
  set -a; . "$ENV_FILE"; set +a
  _sf_kept=""
  for _sf_kv in ${_sf_keep[@]+"${_sf_keep[@]}"}; do
    _sf_k="${_sf_kv%%=*}"
    if [ "${!_sf_k-}" != "${_sf_kv#*=}" ]; then
      export "$_sf_kv"
      _sf_kept+=" $_sf_k"
    fi
  done
  if [ -n "$_sf_kept" ]; then
    echo "[$(date '+%F %T')] 명령 앞에 붙인 값을 쓴다 — $ENV_FILE 의 같은 이름은 무시했다:$_sf_kept" >&2
  fi
  unset _sf_keep _sf_kept _sf_k _sf_kv
elif [ -z "${KR_QUANT_DB:-}" ]; then
  echo "[$(date '+%F %T')] DB 접속정보가 없다 — .env 도 quant-airflow/.env 도 KR_QUANT_DB 도 없다." >&2
  echo "    cp .env.example .env 뒤 KR_QUANT_DB 를 채워라. 화면만 볼 때는 이 배치가 필요 없다 — 합성 데이터는 uv run sw-flow --demo, 받은 폴더는 --dir <폴더>(docs/guide.md §4.3)." >&2
  exit 1
fi
