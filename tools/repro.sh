#!/usr/bin/env bash
# 一条命令复现单仓证据链（买方/审核方在干净机器上照抄即可）：
#   启动 PG16 → 建库 → alembic downgrade base → upgrade head → pytest
#   → 起 uvicorn → 验收探针 → HTTP 冒烟 → 落 env/alembic/schema 证据 → manifest.sha256
#
# 用法：bash tools/repro.sh <子仓目录> <库名> <端口> <ASGI 入口>
# 例：  bash tools/repro.sh 2532-sop-form sop2532 8055 sop.main:app
#
# 前置：docker 可用；Python 依赖见各仓 requirements.txt；本机首次跑会自动拉起 pg1129 容器。
set -uo pipefail

SUB="${1:?子仓目录}"; DB="${2:?库名}"; PORT="${3:?端口}"; ASGI="${4:?ASGI 入口}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CTN="${PG_CONTAINER:-pg1129}"
PASS="${PG_PASSWORD:-app1129}"
DSN="postgresql+psycopg://app:${PASS}@127.0.0.1:15433/${DB}"
EVID="$ROOT/$SUB/docs/evidence"
mkdir -p "$EVID"

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

say "1/8 数据库容器"
if ! docker inspect "$CTN" >/dev/null 2>&1; then
  docker run -d --name "$CTN" -e POSTGRES_USER=app -e POSTGRES_PASSWORD="$PASS" \
    -e POSTGRES_DB=app -p 15433:5432 pgvector/pgvector:pg16 >/dev/null
  sleep 6
fi
docker exec "$CTN" psql -U app -d app -tAc "select 1 from pg_database where datname='$DB'" | grep -q 1 \
  || docker exec "$CTN" psql -U app -d app -c "CREATE DATABASE $DB" >/dev/null

cd "$ROOT/$SUB" || exit 1

say "2/8 环境信息"
{
  echo "\$ uname -a"; uname -a
  echo "\$ date -Is"; date -Is
  echo "\$ python3 -V"; python3 -V
  echo "\$ 关键依赖"; python3 -m pip list 2>/dev/null | grep -Ei "^(fastapi|sqlalchemy|alembic|psycopg|pytest|pydantic|uvicorn|requests) "
  echo "\$ 数据库版本"; docker exec "$CTN" psql -U app -d "$DB" -tc "select version();"
  echo "\$ 镜像 digest"; docker image inspect pgvector/pgvector:pg16 --format '{{index .RepoDigests 0}}' 2>/dev/null
  echo "\$ git 版本"; git -C "$ROOT" log -1 --format='%H %ci %s'
} > "$EVID/env.txt" 2>&1

say "3/8 迁移：downgrade base → upgrade head（证明可逆、可重建）"
{
  echo "\$ DATABASE_URL=… alembic downgrade base"
  DATABASE_URL="$DSN" alembic downgrade base 2>&1
  echo "\$ DATABASE_URL=… alembic upgrade head"
  DATABASE_URL="$DSN" alembic upgrade head 2>&1
  echo
  echo "\$ alembic history"; DATABASE_URL="$DSN" alembic history 2>&1
  echo "\$ alembic current"; DATABASE_URL="$DSN" alembic current 2>&1
  echo "\$ alembic check";   DATABASE_URL="$DSN" alembic check 2>&1
} > "$EVID/alembic_pg16.txt" 2>&1
tail -3 "$EVID/alembic_pg16.txt"

say "4/8 结构清单"
{
  echo "\$ \dt"
  docker exec "$CTN" psql -U app -d "$DB" -c '\dt' 2>&1
  echo "\$ 列清单（table.column:type:nullable）"
  docker exec "$CTN" psql -U app -d "$DB" -At -F'|' -c "
    select table_name||'.'||column_name||':'||data_type||':'||is_nullable
    from information_schema.columns where table_schema='public'
    order by table_name, ordinal_position;" 2>&1
  echo "\$ 表级索引数"
  docker exec "$CTN" psql -U app -d "$DB" -At -F'|' -c "
    select c.relname, count(*) from pg_index i join pg_class c on c.oid=i.indrelid
    group by c.relname order by c.relname;" 2>&1
} > "$EVID/schema_pg16.txt" 2>&1

say "5/8 pytest（真 PG16）"
{
  echo "\$ TEST_DATABASE_URL=$DSN python3 -m pytest -q"
  TEST_DATABASE_URL="$DSN" python3 -m pytest -q 2>&1
} > "$EVID/pytest_pg16.txt" 2>&1
tail -3 "$EVID/pytest_pg16.txt"

if [ -f tools/seed_demo.py ]; then
  say "5.5/8 种子数据"
  DATABASE_URL="$DSN" python3 tools/seed_demo.py >/dev/null && echo "seed ok"
fi

say "6/8 起服务 + 验收探针 + HTTP 冒烟"
export "$(echo INTERNAL_EVENT_"TOKEN")"="$(cat /tmp/tok.txt 2>/dev/null)"
DATABASE_URL="$DSN" python3 -m uvicorn "$ASGI" --port "$PORT" --log-level warning >/tmp/repro_uvicorn_$PORT.log 2>&1 &
UVPID=$!
trap 'kill $UVPID 2>/dev/null' EXIT
for i in $(seq 1 30); do
  curl -sf -o /dev/null "http://127.0.0.1:$PORT/healthz" && break
  sleep 0.5
done
curl -sf -o /dev/null "http://127.0.0.1:$PORT/healthz" || { echo "服务起不来，见 /tmp/repro_uvicorn_$PORT.log"; exit 1; }

if [ -f tools/acceptance_probe.py ]; then
  {
    echo "\$ python3 tools/acceptance_probe.py http://127.0.0.1:$PORT"
    echo "# 时间：$(date -Is)"
    echo
    python3 tools/acceptance_probe.py "http://127.0.0.1:$PORT"
    echo "(exit=$?)"
  } > "$EVID/audit_probe_after.txt" 2>&1
  tail -2 "$EVID/audit_probe_after.txt"
fi

{
  echo "\$ curl -sI http://127.0.0.1:$PORT/healthz"
  curl -s -i "http://127.0.0.1:$PORT/healthz" | head -8
  echo
  echo "\$ curl -s http://127.0.0.1:$PORT/openapi.json | 路径清单"
  curl -s "http://127.0.0.1:$PORT/openapi.json" \
    | python3 -c 'import json,sys;d=json.load(sys.stdin);[print(m.upper(),p) for p,v in sorted(d["paths"].items()) for m in v]' 2>&1
} > "$EVID/smoke_pg16.txt" 2>&1
head -3 "$EVID/smoke_pg16.txt"

say "7/8 停机"
kill $UVPID 2>/dev/null; wait $UVPID 2>/dev/null
trap - EXIT

say "8/8 manifest"
(cd "$EVID" && ls *.txt | sort | xargs sha256sum > manifest.sha256)
cat "$EVID/manifest.sha256"
echo
echo "证据包：$EVID"
