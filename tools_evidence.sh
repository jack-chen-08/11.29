#!/usr/bin/env bash
# 三单返工证据落盘：PG16 版本 / alembic 链 / schema / pytest 原始输出
set -u
DSN="postgresql+psycopg://app:app1129@127.0.0.1:15433"
ROOT="$HOME/work/rw1129"

one() {
  local sub="$1" db="$2"
  cd "$ROOT/$sub" || return 1
  mkdir -p docs/evidence

  {
    echo "\$ uname -a"; uname -a
    echo "\$ date -Is"; date -Is
    echo "\$ python3 -V"; python3 -V
    echo "\$ pip 关键版本"; python3 -m pip list 2>/dev/null | grep -Ei "^(fastapi|sqlalchemy|alembic|psycopg|pytest|pydantic|uvicorn) "
    echo "\$ docker image digest"; docker image inspect pgvector/pgvector:pg16 --format '{{index .RepoDigests 0}}' 2>/dev/null
  } > docs/evidence/env.txt

  {
    echo "\$ docker exec pg1129 psql -U app -d $db -tc 'select version();'"
    docker exec pg1129 psql -U app -d "$db" -tc "select version();" 2>&1
  } > docs/evidence/pg16_version.txt

  {
    echo "\$ DATABASE_URL=${DSN}/${db} alembic history"
    DATABASE_URL="${DSN}/${db}" alembic history 2>&1
    echo
    echo "\$ DATABASE_URL=${DSN}/${db} alembic current"
    DATABASE_URL="${DSN}/${db}" alembic current 2>&1
    echo
    echo "\$ DATABASE_URL=${DSN}/${db} alembic check"
    DATABASE_URL="${DSN}/${db}" alembic check 2>&1
  } > docs/evidence/alembic_pg16.txt

  {
    echo "\$ psql -c '\dt'"
    docker exec pg1129 psql -U app -d "$db" -c '\dt' 2>&1
    echo
    echo "\$ psql 列清单（table.column:type:nullable）"
    docker exec pg1129 psql -U app -d "$db" -At -F'|' -c "
      select table_name||'.'||column_name||':'||data_type||':'||is_nullable
      from information_schema.columns where table_schema='public'
      order by table_name, ordinal_position;" 2>&1
    echo
    echo "\$ psql 约束与索引计数"
    docker exec pg1129 psql -U app -d "$db" -At -F'|' -c "
      select c.relname, count(*) from pg_index i join pg_class c on c.oid=i.indrelid
      group by c.relname order by c.relname;" 2>&1
  } > docs/evidence/schema_pg16.txt

  {
    echo "\$ TEST_DATABASE_URL=${DSN}/${db} python3 -m pytest -q"
    TEST_DATABASE_URL="${DSN}/${db}" python3 -m pytest -q 2>&1
  } > docs/evidence/pytest_pg16.txt
  (cd docs/evidence && ls *.txt | grep -v manifest | sort | xargs sha256sum > manifest.sha256)
  echo "--- $sub"; tail -2 docs/evidence/pytest_pg16.txt; echo "manifest: $(wc -l < docs/evidence/manifest.sha256) 项"
}

one 2532-sop-form sop2532
one 1981-sd-items sd1981
one 1968-academy-sync acad1968
