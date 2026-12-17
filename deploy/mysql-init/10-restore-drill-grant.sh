#!/bin/sh
# Runs once, on the first start of an EMPTY MySQL volume (official mysql image: /docker-entrypoint-initdb.d).
# The image has already created MYSQL_DATABASE and MYSQL_USER (privileges on that database only). This adds the
# scratch database "<MYSQL_DATABASE>_restore" for restore drills (deploy/restore.sh), so backups can be tested with
# the application user and the root password never has to be given to the backup container.
set -eu
scratch="$(printf '%s' "${MYSQL_DATABASE}_restore" | sed 's/_/\\_/g')"   # "_" is a wildcard in GRANT names
mysql --protocol=socket -uroot --password="$MYSQL_ROOT_PASSWORD" <<SQL
GRANT ALL PRIVILEGES ON \`${scratch}\`.* TO '${MYSQL_USER}'@'%';
SQL
echo "restore-drill database ${MYSQL_DATABASE}_restore granted to ${MYSQL_USER}"
