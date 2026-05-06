import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'controlledmotives.settings')
django.setup()

from django.db import connection


# ─── Helpers ────────────────────────────────────────────────────────────────

def column_exists(cursor, table, column):
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.columns
            WHERE table_name = %s AND column_name = %s
        );
    """, [table, column])
    return cursor.fetchone()[0]


def table_exists(cursor, table):
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM information_schema.tables
            WHERE table_name = %s
        );
    """, [table])
    return cursor.fetchone()[0]


def index_exists(cursor, index_name):
    cursor.execute("""
        SELECT EXISTS (
            SELECT FROM pg_indexes
            WHERE indexname = %s
        );
    """, [index_name])
    return cursor.fetchone()[0]


def add_column(cursor, table, column, definition):
    if column_exists(cursor, table, column):
        print(f"    ↩  {column} already exists — skipping")
    else:
        cursor.execute(f'ALTER TABLE {table} ADD COLUMN {column} {definition};')
        print(f"    ✅ {column} added")


def create_index(cursor, index_name, table, column):
    if index_exists(cursor, index_name):
        print(f"    ↩  index {index_name} already exists — skipping")
    else:
        cursor.execute(f'CREATE INDEX {index_name} ON {table} ({column});')
        print(f"    ✅ index {index_name} created")


def record_migration(cursor, app, name):
    cursor.execute("""
        INSERT INTO django_migrations (app, name, applied)
        SELECT %s, %s, NOW()
        WHERE NOT EXISTS (
            SELECT 1 FROM django_migrations
            WHERE app = %s AND name = %s
        );
    """, [app, name, app, name])
    print(f"    ✅ migration entry recorded → {app}.{name}")


# ─── profiles_post ───────────────────────────────────────────────────────────

def patch_profiles_post(cursor):
    print("\n── profiles_post columns ──────────────────────────────────────────")

    columns = [
        ('token_id',           'VARCHAR(100) NULL'),
        ('mint_status',        "VARCHAR(20)  NOT NULL DEFAULT 'pending'"),
        ('art_type',           "VARCHAR(100) NOT NULL DEFAULT ''"),
        ('blockchain',         "VARCHAR(50)  NOT NULL DEFAULT 'ethereum'"),
        ('is_nft',             'BOOLEAN      NOT NULL DEFAULT FALSE'),
        ('is_for_sale',        'BOOLEAN      NOT NULL DEFAULT TRUE'),
        ('blockchain_address', "VARCHAR(42)  NOT NULL DEFAULT ''"),
        ('transaction_id',     "VARCHAR(100) NOT NULL DEFAULT ''"),
        ('mint_date',          'TIMESTAMPTZ NULL'),
        ('caption',            'TEXT NULL'),
        ('in_feed',            'BOOLEAN      NOT NULL DEFAULT FALSE'),
        ('is_active',          'BOOLEAN      NOT NULL DEFAULT TRUE'),
    ]

    for col, defn in columns:
        add_column(cursor, 'profiles_post', col, defn)

    record_migration(cursor, 'profiles', '0002_post_missing_fields')


# ─── profiles_savedartwork ───────────────────────────────────────────────────

def patch_profiles_savedartwork(cursor):
    print("\n── profiles_savedartwork table ────────────────────────────────────")

    if table_exists(cursor, 'profiles_savedartwork'):
        print("    ↩  profiles_savedartwork already exists — skipping")
    else:
        cursor.execute("""
            CREATE TABLE profiles_savedartwork (
                id          bigserial    PRIMARY KEY,
                artwork_id  varchar(255) NOT NULL,
                saved_at    timestamptz  NOT NULL DEFAULT now(),
                artwork_data jsonb       NOT NULL DEFAULT '{}',
                user_id     bigint       NOT NULL
                            REFERENCES profiles_customuser(id) ON DELETE CASCADE,
                CONSTRAINT profiles_savedartwork_user_id_artwork_id_key
                    UNIQUE (user_id, artwork_id)
            );
        """)
        create_index(cursor,
                     'profiles_savedartwork_user_id_idx',
                     'profiles_savedartwork', 'user_id')
        record_migration(cursor, 'profiles', '0003_savedartwork')
        print("    ✅ profiles_savedartwork created")


# ─── profiles_follow (bonus — common companion table) ───────────────────────

def patch_profiles_follow(cursor):
    print("\n── profiles_follow table ──────────────────────────────────────────")

    if table_exists(cursor, 'profiles_follow'):
        print("    ↩  profiles_follow already exists — skipping")
    else:
        cursor.execute("""
            CREATE TABLE profiles_follow (
                id          bigserial   PRIMARY KEY,
                created_at  timestamptz NOT NULL DEFAULT now(),
                follower_id bigint      NOT NULL
                            REFERENCES profiles_customuser(id) ON DELETE CASCADE,
                following_id bigint     NOT NULL
                            REFERENCES profiles_customuser(id) ON DELETE CASCADE,
                CONSTRAINT profiles_follow_follower_following_key
                    UNIQUE (follower_id, following_id)
            );
        """)
        create_index(cursor,
                     'profiles_follow_follower_id_idx',
                     'profiles_follow', 'follower_id')
        create_index(cursor,
                     'profiles_follow_following_id_idx',
                     'profiles_follow', 'following_id')
        record_migration(cursor, 'profiles', '0004_follow')
        print("    ✅ profiles_follow created")


# ─── profiles_notification (bonus) ──────────────────────────────────────────

def patch_profiles_notification(cursor):
    print("\n── profiles_notification table ────────────────────────────────────")

    if table_exists(cursor, 'profiles_notification'):
        print("    ↩  profiles_notification already exists — skipping")
    else:
        cursor.execute("""
            CREATE TABLE profiles_notification (
                id          bigserial    PRIMARY KEY,
                verb        varchar(255) NOT NULL DEFAULT '',
                is_read     boolean      NOT NULL DEFAULT FALSE,
                created_at  timestamptz  NOT NULL DEFAULT now(),
                extra_data  jsonb        NOT NULL DEFAULT '{}',
                actor_id    bigint       NOT NULL
                            REFERENCES profiles_customuser(id) ON DELETE CASCADE,
                recipient_id bigint      NOT NULL
                            REFERENCES profiles_customuser(id) ON DELETE CASCADE,
                post_id     bigint       NULL
                            REFERENCES profiles_post(id) ON DELETE SET NULL
            );
        """)
        create_index(cursor,
                     'profiles_notification_recipient_id_idx',
                     'profiles_notification', 'recipient_id')
        record_migration(cursor, 'profiles', '0005_notification')
        print("    ✅ profiles_notification created")


# ─── profiles_customuser extra columns (bonus) ──────────────────────────────

def patch_profiles_customuser(cursor):
    print("\n── profiles_customuser extra columns ──────────────────────────────")

    columns = [
        ('bio',              'TEXT NULL'),
        ('avatar',           "VARCHAR(200) NOT NULL DEFAULT ''"),
        ('wallet_address',   "VARCHAR(42)  NOT NULL DEFAULT ''"),
        ('is_artist',        'BOOLEAN      NOT NULL DEFAULT FALSE'),
        ('website',          "VARCHAR(200) NOT NULL DEFAULT ''"),
        ('twitter_handle',   "VARCHAR(100) NOT NULL DEFAULT ''"),
        ('instagram_handle', "VARCHAR(100) NOT NULL DEFAULT ''"),
    ]

    for col, defn in columns:
        add_column(cursor, 'profiles_customuser', col, defn)

    record_migration(cursor, 'profiles', '0006_customuser_extra_fields')


# ─── Entry point ────────────────────────────────────────────────────────────

def main():
    with connection.cursor() as cursor:
        patch_profiles_post(cursor)
        patch_profiles_savedartwork(cursor)
        patch_profiles_follow(cursor)
        patch_profiles_notification(cursor)
        patch_profiles_customuser(cursor)

    print("\n🎉 Done! All missing columns and tables have been patched.\n")


if __name__ == '__main__':
    main()