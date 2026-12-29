#!/bin/bash
set -e

# An unset or empty value keeps Celery's CPU-based default.
worker_args=()
if [[ -n "${CELERY_WORKER_CONCURRENCY:-}" ]]; then
    if [[ ! "$CELERY_WORKER_CONCURRENCY" =~ ^[1-9][0-9]*$ ]]; then
        echo "CELERY_WORKER_CONCURRENCY must be a positive integer." >&2
        exit 1
    fi
    worker_args+=(--concurrency="$CELERY_WORKER_CONCURRENCY")
fi

python manage.py wait_for_db
# Wait for migrations
python manage.py wait_for_migrations
# Run the processes
exec celery -A plane worker -l info "${worker_args[@]}"
