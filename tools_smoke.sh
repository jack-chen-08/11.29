#!/usr/bin/env bash
# 三单返工冒烟：真 uvicorn + 真 PG16，抓 HTTP 原始报文到 docs/evidence/smoke_pg16.txt
set -u
DSN="postgresql+psycopg://app:app1129@127.0.0.1:15433"
ROOT="$HOME/work/rw1129"

run_one() {
  local sub="$1" app="$2" port="$3" db="$4" bizes="$5"
  cd "$ROOT/$sub" || return 1
  mkdir -p docs/evidence
  local out="docs/evidence/smoke_pg16.txt"
  {
    echo "\$ DATABASE_URL=$DSN/$db alembic downgrade base && alembic upgrade head"
    DATABASE_URL="$DSN/$db" alembic downgrade base 2>&1 | tail -2
    DATABASE_URL="$DSN/$db" alembic upgrade head 2>&1
    echo
    DATABASE_URL="$DSN/$db" python3 -m uvicorn "$app" --port "$port" --log-level warning &
    local pid=$!
    for _ in 1 2 3 4 5 6 7 8 9 10; do sleep 0.6; curl -sf "http://127.0.0.1:$port/healthz" >/dev/null && break; done
    echo "\$ curl -i http://127.0.0.1:$port/healthz"
    curl -s -i "http://127.0.0.1:$port/healthz" | sed -n '1,8p'
    echo
    local IFS=';'
    for spec in $bizes; do
      local method="${spec%% *}" path="${spec#* }"
      echo "\$ curl -i -X $method http://127.0.0.1:$port$path"
      curl -s -i -X "$method" "http://127.0.0.1:$port$path" | sed -n '1,14p'
      echo
    done
    echo "\$ curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:$port/openapi.json"
    curl -s -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:$port/openapi.json"
    kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
  } > "$out" 2>&1
  echo "--- $sub -> $out"; tail -4 "$out"
}

run_one 2532-sop-form sop.main:app 8041 sop2532 "GET /api/sop/forms"
run_one 1981-sd-items sd.main:app 8042 sd1981 "GET /api/sd/items"
run_one 1968-academy-sync academy.main:app 8043 acad1968 "GET /api/academy/crm/state;GET /api/academy/records/none"
