#!/bin/bash
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v app_password="$CENTINELA_APP_PASSWORD" <<'SQL'
CREATE ROLE centinela_app LOGIN PASSWORD :'app_password';
GRANT USAGE ON SCHEMA centinela_app TO centinela_app;
GRANT SELECT, INSERT, UPDATE ON centinela_app.estado TO centinela_app;
GRANT SELECT, INSERT ON centinela_app.auditoria TO centinela_app;
GRANT SELECT, INSERT ON centinela_app.simulaciones TO centinela_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA centinela_app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO centinela_app;
SQL
