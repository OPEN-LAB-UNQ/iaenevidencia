#!/usr/bin/env bash
set -euo pipefail
cd /home/verificador
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/postgres_schema.sql >/dev/null
python3 scripts/import_reports_to_postgres.py --database ia_evidencia --psql /usr/bin/psql --write-sql /home/verificador/db/import_current_reports.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/import_current_reports.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/method_v2_schema.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/human_review_schema.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/save_daily_snapshot.sql
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/method_v2_schema.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/human_review_schema.sql >/dev/null
runuser -u postgres -- psql -d ia_evidencia -v ON_ERROR_STOP=1 -f /home/verificador/db/serie_schema.sql >/dev/null
python3 scripts/import_human_reviews_jsonl.py >/dev/null
python3 scripts/export_methodology_metrics.py >/dev/null
runuser -u postgres -- psql -d ia_evidencia -c "select * from iae_v_presentation_summary_v1_v2;"

