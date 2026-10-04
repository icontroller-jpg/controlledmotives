"""
profiles/bloom.py
------------------
A Bloom filter that pre-screens username searches so a query that can't
possibly match anything skips the DB entirely.

NO REDIS. The bitset lives in a single Postgres row (UsernameBloomFilter
in models.py). Writes (add_username) lock that row with
select_for_update() for the duration of the update -- Postgres has no
per-bit atomic primitive like Redis SETBIT, so the row lock is what
guarantees a concurrent signup can never silently drop another signup's
bit. A dropped bit would be a false NEGATIVE -- a real username
permanently unsearchable -- which is the one failure mode a Bloom filter
is never allowed to produce. False POSITIVES (an occasional unnecessary
DB query) are fine and expected.

Reads (might_contain) take no lock -- a plain SELECT is enough, since
reads never modify anything and a momentarily-stale read only matters if
you search for a username in the same instant another request is still
creating it, which isn't a real scenario (the signup request that creates
the user completes, and commits, before that user could tell anyone to
search for them).

WHY SUBSTRINGS, NOT JUST PREFIXES:
search_users() and search() both match with `username__icontains`, i.e.
ANY substring, not just a prefix -- "ico" has to match "palicon" too. A
prefix-only Bloom filter would wrongly reject that. So every username is
indexed by ALL of its substrings. Usernames are capped at 30 chars
(_sanitize_username), so one username contributes at most
30*31/2 = 465 substrings -- cheap enough to index on every signup.

WHY THIS DOESN'T COVER ARTWORK TITLES:
Titles aren't length-capped the way usernames are, and search() matches
across the whole title including spaces. Full-substring indexing doesn't
scale the same way for unbounded strings, so title search in search() is
left exactly as it was -- always hits the DB.
"""
import hashlib

from django.db import transaction

from .models import UsernameBloomFilter, BLOOM_BITS, BLOOM_BYTES

BLOOM_HASHES = 5   # tuned for roughly 100k usernames' worth of substrings


def _bit_positions(token: str):
    token_bytes = token.lower().encode("utf-8")
    for i in range(BLOOM_HASHES):
        h = hashlib.blake2b(token_bytes, digest_size=8, person=str(i).encode()).digest()
        yield int.from_bytes(h, "big") % BLOOM_BITS


def _all_substrings(username: str):
    u = username.lower()
    n = len(u)
    for i in range(n):
        for j in range(i + 1, n + 1):
            yield u[i:j]


def add_username(username: str) -> None:
    """
    Call once, right after a username is created -- in register(),
    google_signup(), google_auth(), google_callback(), and
    artist_signup(), wherever CustomUser.objects.create_user(...) runs.
    Safe to call more than once for the same username (setting an
    already-set bit is a no-op).
    """
    if not username:
        return

    bit_positions = set()
    for sub in _all_substrings(username):
        bit_positions.update(_bit_positions(sub))

    with transaction.atomic():
        row, _ = (
            UsernameBloomFilter.objects
            .select_for_update()
            .get_or_create(id=1, defaults={"bits": bytes(BLOOM_BYTES)})
        )
        buf = bytearray(row.bits) if row.bits else bytearray(BLOOM_BYTES)
        if len(buf) < BLOOM_BYTES:
            buf.extend(bytes(BLOOM_BYTES - len(buf)))
        for bit in bit_positions:
            byte_i, bit_i = divmod(bit, 8)
            buf[byte_i] |= (1 << bit_i)
        row.bits = bytes(buf)
        row.save(update_fields=["bits", "updated_at"])


def might_contain(query: str) -> bool:
    """
    True  = a username MIGHT contain this substring -> go hit the DB.
    False = DEFINITELY no username contains it -> skip the DB entirely.

    Fails open (returns True) if the filter row doesn't exist yet or on
    any unexpected error, so a problem here never hides real search
    results -- worst case you just lose the optimization for that one
    request, which is the only acceptable direction to fail in.
    """
    query = (query or "").strip().lower()
    if not query:
        return True
    try:
        row = UsernameBloomFilter.objects.filter(id=1).first()
        if row is None or not row.bits:
            return True  # filter not built yet -- never block a real search over this
        buf = row.bits
        for bit in _bit_positions(query):
            byte_i, bit_i = divmod(bit, 8)
            if byte_i >= len(buf) or not (buf[byte_i] & (1 << bit_i)):
                return False
        return True
    except Exception:
        return True


def rebuild_from_db() -> int:
    """
    Full rebuild from the real CustomUser table. Run this ONCE after
    deploying (see shell command below) so the filter covers every
    existing user, not just ones created after this went live. Run it
    again any time you suspect drift -- there's no way to remove a
    deleted user's bits from a Bloom filter, so clearing and rebuilding
    is the only way to shrink false-positive rate back down after mass
    account deletions.

    One-time setup, after deploying:
        python manage.py shell -c "from profiles.bloom import rebuild_from_db; print(rebuild_from_db())"
    """
    from django.contrib.auth import get_user_model
    User = get_user_model()

    with transaction.atomic():
        row, _ = (
            UsernameBloomFilter.objects
            .select_for_update()
            .get_or_create(id=1, defaults={"bits": bytes(BLOOM_BYTES)})
        )
        row.bits = bytes(BLOOM_BYTES)  # clear first -- stale bits only ever inflate false positives
        row.save(update_fields=["bits", "updated_at"])

    count = 0
    for username in User.objects.values_list("username", flat=True).iterator():
        add_username(username)
        count += 1
    return count