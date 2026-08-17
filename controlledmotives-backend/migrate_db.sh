#!/usr/bin/env bash
# ── migrate_db.sh ────────────────────────────────────────────────────────
# Dumps the OLD (Oregon) Render Postgres DB and restores it into the NEW
# (Frankfurt) Render Postgres DB, using the official postgres:16 Docker
# image so no local pg_dump/pg_restore install is needed.
#
# Usage:
#   chmod +x migrate_db.sh
#   ./migrate_db.sh
#
# Safety:
#   - Stops immediately if any command fails (set -e).
#   - Verifies the dump file is non-trivial before touching the new DB.
#   - Asks for explicit "yes" confirmation before dropping the new schema,
#     since that step is irreversible.
# ───────────────────────────────────────────────────────────────────────

set -e

OLD_DB_URL="postgresql://controlled_db_user:f43iaHWQY3zEbh0gMGbEHdKCGg0i8iOH@dpg-d7iflp1j2pic73aqc7lg-a.oregon-postgres.render.com/controlled_db"
NEW_DB_URL="postgresql://controlled_db_frankfurt_user:adudFDPGiK5sjUMQVIEFxzmeKWrSU6Ma@dpg-da03r8dg1s2s73c96aj0-a.frankfurt-postgres.render.com/controlled_db_frankfurt"

DUMP_FILE="old_backup.dump"
PG_IMAGE="postgres:16"

echo "── Step 1: Checking Docker ──────────────────────────────────────"
if ! docker ps > /dev/null 2>&1; then
  echo "ERROR: Docker doesn't seem to be running. Start Docker Desktop and try again."
  exit 1
fi
echo "Docker is up."

echo ""
echo "── Step 2: Dumping OLD database (Oregon) ────────────────────────"
docker run --rm -v "$(pwd)":/backup "$PG_IMAGE" \
  pg_dump "$OLD_DB_URL" -Fc -f "/backup/$DUMP_FILE"

if [ ! -f "$DUMP_FILE" ]; then
  echo "ERROR: Dump file was not created. Aborting before touching the new DB."
  exit 1
fi

DUMP_SIZE=$(stat -c%s "$DUMP_FILE" 2>/dev/null || stat -f%z "$DUMP_FILE" 2>/dev/null)
echo "Dump created: $DUMP_FILE ($DUMP_SIZE bytes)"

if [ "$DUMP_SIZE" -lt 1000 ]; then
  echo "ERROR: Dump file looks suspiciously small ($DUMP_SIZE bytes)."
  echo "Aborting before touching the new DB. Check the OLD_DB_URL and try again."
  exit 1
fi

echo ""
echo "── Step 3: Confirm before wiping the NEW database ───────────────"
echo "This will DROP and recreate the public schema on:"
echo "  $NEW_DB_URL"
echo ""
read -p "Type 'yes' to continue: " CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Aborted by user. Your dump file is saved at $DUMP_FILE — nothing else was touched."
  exit 1
fi

echo ""
echo "── Step 4: Clearing NEW database schema (Frankfurt) ─────────────"
docker run --rm "$PG_IMAGE" \
  psql "$NEW_DB_URL" -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

echo ""
echo "── Step 5: Restoring dump into NEW database (Frankfurt) ─────────"
docker run --rm -v "$(pwd)":/backup "$PG_IMAGE" \
  pg_restore --no-owner --no-acl -d "$NEW_DB_URL" "/backup/$DUMP_FILE"

echo ""
echo "── Step 6: Spot-check ────────────────────────────────────────────"
docker run --rm "$PG_IMAGE" \
  psql "$NEW_DB_URL" -c "SELECT count(*) AS customuser_count FROM profiles_customuser;"

echo ""
echo "── Done ──────────────────────────────────────────────────────────"
echo "Verify the row count above matches what you expect, then check a"
echo "couple more tables manually if needed, e.g.:"
echo "  docker run --rm $PG_IMAGE psql \"$NEW_DB_URL\" -c \"SELECT count(*) FROM profiles_artwork;\""
echo ""
echo "Next steps (not automated by this script):"
echo "  1. In Render, confirm your web service's DATABASE_URL points at the Frankfurt DB."
echo "  2. Redeploy the web service."
echo "  3. Rotate both Postgres passwords (Render dashboard -> Database -> Info -> reset password)"
echo "     since they've been shared in plaintext in this chat, then update DATABASE_URL."