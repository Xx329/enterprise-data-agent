#!/bin/bash
set -eu
[[ "$MYSQL_READER_PASSWORD" =~ ^[a-fA-F0-9]{48}$ ]] || exit 1
MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql --protocol=socket -uroot <<SQL
CREATE USER 'reader'@'%' IDENTIFIED BY '${MYSQL_READER_PASSWORD}';
GRANT SELECT ON eda.* TO 'reader'@'%';
SQL
