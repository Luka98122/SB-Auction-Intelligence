#!/bin/bash
# Show how many sales are stored and how much disk they use.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

docker exec -i -e MYSQL_PWD="$MYSQL_PASSWORD" skyblock_mysql \
    mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" --table -e "
ANALYZE TABLE auctions;
SELECT (SELECT COUNT(*) FROM auctions) AS sales,
       ROUND((data_length + index_length) / 1024 / 1024, 2) AS size_mb
FROM information_schema.tables
WHERE table_schema = DATABASE() AND table_name = 'auctions';"
