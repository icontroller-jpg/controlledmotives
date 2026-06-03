import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'controlledmotives.settings')
django.setup()

from django.db import connection


# ─── Helpers ────────────────────────────────────────────────────────────────

def record_migration(cursor, app, name):
    cursor.execute("""
        INSERT INTO django_migrations (app, name, applied)
        SELECT %s, %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = %s AND name = %s
        );
    """, [app, name, app, name])
    print(f"    ✅ migration recorded → {app}.{name}")


def get_all_columns(cursor, table):
    """Return list of (column_name, data_type, is_nullable, column_default) for a table."""
    cursor.execute("""
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_name = %s
        ORDER BY ordinal_position;
    """, [table])
    return cursor.fetchall()


def count_nulls(cursor, table, column):
    cursor.execute(
        f'SELECT COUNT(*) FROM {table} WHERE "{column}" IS NULL;'
    )
    return cursor.fetchone()[0]


def table_exists(cursor, table):
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.tables
            WHERE table_name = %s
        );
    """, [table])
    return cursor.fetchone()[0]


# ─── Audit ──────────────────────────────────────────────────────────────────

def audit_table(cursor, table):
    """
    Find every NOT NULL column that currently has NULL values in it.
    Returns list of dicts with problem columns.
    """
    if not table_exists(cursor, table):
        print(f"  ⚠️  Table '{table}' does not exist — skipping")
        return []

    columns = get_all_columns(cursor, table)
    problems = []

    for col_name, data_type, is_nullable, col_default in columns:
        if is_nullable == 'NO':
            null_count = count_nulls(cursor, table, col_name)
            if null_count > 0:
                problems.append({
                    'column':    col_name,
                    'data_type': data_type,
                    'default':   col_default,
                    'nulls':     null_count,
                })

    return problems


# ─── Fix ────────────────────────────────────────────────────────────────────

# Maps data_type → safe fallback value when no DEFAULT is set
FALLBACK_DEFAULTS = {
    'character varying': "''",
    'text':              "''",
    'boolean':           'FALSE',
    'integer':           '0',
    'bigint':            '0',
    'smallint':          '0',
    'numeric':           '0',
    'double precision':  '0',
    'real':              '0',
    'timestamp with time zone':    'NOW()',
    'timestamp without time zone': 'NOW()',
    'date':              'NOW()',
    'jsonb':             "'{}'",
    'json':              "'{}'",
    'uuid':              "gen_random_uuid()",
}

# Per-column overrides — add any you want here
COLUMN_OVERRIDES = {
    'website':          "''",
    'twitter_handle':   "''",
    'instagram_handle': "''",
    'wallet_address':   "''",
    'bio':              "''",
    'avatar':           "''",
    'city':             "''",
    'gallery_name':     "''",
    'user_type':        "'free'",
    'is_verified':      'FALSE',
    'is_artist':        'FALSE',
    'is_active':        'TRUE',
    'in_feed':          'FALSE',
    'is_for_sale':      'TRUE',
    'is_nft':           'FALSE',
    'mint_status':      "'pending'",
    'blockchain':       "'ethereum'",
    'blockchain_address': "''",
    'transaction_id':   "''",
    'art_type':         "''",
    'caption':          "''",
}


def safe_default(col_name, data_type, existing_default):
    """Return the SQL literal to use for backfilling and DEFAULT."""
    if col_name in COLUMN_OVERRIDES:
        return COLUMN_OVERRIDES[col_name]
    if existing_default:
        return existing_default  # already has one, reuse it
    return FALLBACK_DEFAULTS.get(data_type, "''")


def fix_column(cursor, table, col):
    column    = col['column']
    data_type = col['data_type']
    existing  = col['default']
    nulls     = col['nulls']
    fill      = safe_default(column, data_type, existing)

    print(f"\n  ── {column} ({data_type}) — {nulls} NULL row(s)")

    # 1. Drop NOT NULL temporarily
    cursor.execute(f'ALTER TABLE {table} ALTER COLUMN "{column}" DROP NOT NULL;')
    print(f"     → NOT NULL dropped")

    # 2. Ensure a DEFAULT is set
    if not existing:
        cursor.execute(f'ALTER TABLE {table} ALTER COLUMN "{column}" SET DEFAULT {fill};')
        print(f"     → DEFAULT set to {fill}")
    else:
        print(f"     ↩  DEFAULT already exists ({existing})")

    # 3. Backfill NULLs
    cursor.execute(f'UPDATE {table} SET "{column}" = {fill} WHERE "{column}" IS NULL;')
    print(f"     → backfilled {nulls} row(s) with {fill}")

    # 4. Re-apply NOT NULL
    cursor.execute(f'ALTER TABLE {table} ALTER COLUMN "{column}" SET NOT NULL;')
    print(f"     ✅ NOT NULL restored")


# ─── Tables to check ────────────────────────────────────────────────────────

TABLES = [
    'profiles_customuser',
    'profiles_post',
    'profiles_savedartwork',
    'profiles_follow',
    'profiles_notification',
    'profiles_artwork',
    'profiles_gallery',
    'profiles_profile',
]


# ─── Entry point ────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  fix_nulls.py")
    print("  Audits and fixes NOT NULL violations across all tables")
    print("=" * 60)

    total_fixed = 0

    with connection.cursor() as cursor:

        for table in TABLES:
            print(f"\n{'─'*60}")
            print(f"  Checking: {table}")
            print(f"{'─'*60}")

            problems = audit_table(cursor, table)

            if not problems:
                print("  ✅ No NOT NULL violations found")
                continue

            print(f"  ⚠️  Found {len(problems)} column(s) with NULL violations:")
            for p in problems:
                print(f"     • {p['column']} ({p['data_type']}) — {p['nulls']} NULL row(s)")

            for col in problems:
                fix_column(cursor, table, col)
                total_fixed += 1

        # Record the migrations that were causing trouble
        print(f"\n{'─'*60}")
        print("  Syncing Django migration table")
        print(f"{'─'*60}")
        record_migration(cursor, 'profiles', '0008_customuser_city_customuser_gallery_name_and_more')
        record_migration(cursor, 'profiles', '0009_customuser_website_alter_customuser_city')

    print(f"\n{'='*60}")
    if total_fixed:
        print(f"  🎉 Fixed {total_fixed} column(s) across {len(TABLES)} table(s).")
    else:
        print(f"  🎉 All clean — no NULL violations found.")
    print(f"{'='*60}")
    print("\n  Run this to confirm everything is synced:")
    print("  python manage.py migrate")
    print("  → Should print: No migrations to apply.\n")


if __name__ == '__main__':
    main()