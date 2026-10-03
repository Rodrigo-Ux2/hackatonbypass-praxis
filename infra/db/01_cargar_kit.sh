#!/bin/bash
# Carga el kit de datos del hackatón y crea el rol de solo lectura para los agentes.
# Lo ejecuta la imagen de Postgres una sola vez, cuando el volumen de datos está vacío.
set -euo pipefail

if [ ! -f /kit/datos/sql/01_esquema.sql ]; then
  echo "No se encontró el kit en /kit. Descomprima Kit_Equipos en data/ o defina KIT_DIR en .env" >&2
  exit 1
fi

cd /kit/datos
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -f sql/01_esquema.sql -f sql/02_carga.sql -f sql/03_capa_semantica.sql

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  -v ro_password="$CENTINELA_RO_PASSWORD" <<'SQL'
-- En public: 08_politicas_vector.sql y backend/conocimiento/vectorial.py usan public.vector. Sin esquema explícito
-- quedaría en "centinela" (el esquema que coincide con el usuario) y 08 fallaría.
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;
CREATE ROLE centinela_ro LOGIN PASSWORD :'ro_password';
ALTER ROLE centinela_ro SET search_path TO centinela;
GRANT USAGE ON SCHEMA centinela TO centinela_ro;
-- fecha_corte() del kit lee inventario_diario sin calificar y con permisos de quien la llama:
-- sin esto el rol de solo lectura no puede usar las vistas que la invocan.
ALTER FUNCTION centinela.fecha_corte() SECURITY DEFINER SET search_path = centinela;
-- Solo las vistas de métricas. Quien cree vistas nuevas debe repetir el GRANT.
DO $$
DECLARE v record;
BEGIN
  FOR v IN SELECT table_name FROM information_schema.views
           WHERE table_schema = 'centinela' AND table_name LIKE 'v\_%' LOOP
    EXECUTE format('GRANT SELECT ON centinela.%I TO centinela_ro', v.table_name);
  END LOOP;
END $$;
SQL
