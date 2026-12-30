#!/bin/bash
# Show stored sales. Usage: helper/peek.sh [count] [random]
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

LIMIT=${1:-15}
[[ "$LIMIT" =~ ^[0-9]+$ ]] || { echo "Usage: $0 [count] [random]" >&2; exit 1; }
ORDER="end_time DESC"
[[ "${2:-}" == rand* ]] && ORDER="RAND()"

docker exec -i -e MYSQL_PWD="$MYSQL_PASSWORD" skyblock_mysql \
    mysql -u "$MYSQL_USER" "$MYSQL_DATABASE" --table -e "
SELECT final_price, end_time, LENGTH(item_bytes) AS bytes_len, RIGHT(auction_uuid, 10) AS auction_tail
FROM auctions ORDER BY $ORDER LIMIT $LIMIT;"
