# PG CRUD UI

Lightweight web UI for PostgreSQL-compatible CRUD operations. It executes SQL through the local `psql` command, which is more compatible with Infinity than GUI tools or drivers that probe PostgreSQL system catalogs. It defaults to the local RAGFlow Infinity PostgreSQL-compatible endpoint:

```text
host: localhost
port: 5432
database: default_db
```

Run:

```bash
env UV_CACHE_DIR=/tmp/uv-cache UV_LINK_MODE=copy uv run python tools/pg-crud-ui/app.py
```

Open:

```text
http://127.0.0.1:7860
```

Environment overrides:

```bash
PG_CRUD_HOST=localhost
PG_CRUD_PORT=5432
PG_CRUD_DATABASE=default_db
PG_CRUD_USER=
PG_CRUD_PASSWORD=
PG_CRUD_UI_HOST=127.0.0.1
PG_CRUD_UI_PORT=7860
```

Notes:

- The app avoids PostgreSQL GUI metadata probes such as `pg_database`.
- For full PostgreSQL, table and column metadata comes from `information_schema`.
- For Infinity, metadata falls back to `show tables` and `select * from table limit 0`.
- Update and delete use the selected row values as the `where` predicate when no primary key metadata is available.
- This is a local admin tool. Keep it bound to `127.0.0.1` unless you have network access controls in place.
