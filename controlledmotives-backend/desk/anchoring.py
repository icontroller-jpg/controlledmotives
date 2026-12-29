"""Tamper-evident anchoring of provenance records.

Only a 32-byte Merkle root ever leaves the platform. The record, its salt and the proof stay with the owner, who can
hand a verifier the proof bundle. A token is not used and nothing here transfers title: it proves that this exact
record existed, unchanged, no later than the anchoring time.

Hashing (all SHA-256, with domain separation so a leaf can never be mistaken for an inner node):
    leaf = sha256(0x00 || salt || canonical_json(record))
    node = sha256(0x01 || left || right)       an odd node at any level is carried up unchanged
"""
import hashlib
import json
import secrets

VERSION = 1
FIELDS = ('artist_name', 'title', 'year', 'medium', 'dimensions', 'edition', 'acquired_on', 'acquired_from')


def snapshot_of(holding):
    """What gets sealed. Identity, acquisition and provenance only: no prices, notes, locations or people's contact data."""
    rec = {'v': VERSION}
    for f in FIELDS:
        val = getattr(holding, f)
        rec[f] = val.isoformat() if hasattr(val, 'isoformat') else (val if val not in (None,) else '')
    rec['provenance'] = [{k: e.get(k, '') for k in ('from_year', 'to_year', 'holder', 'note')}
                         for e in (holding.provenance or [])]
    return rec


def canonical(record):
    return json.dumps(record, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def new_salt():
    return secrets.token_hex(16)


def leaf_hash(salt_hex, canonical_json):
    return hashlib.sha256(b'\x00' + bytes.fromhex(salt_hex) + canonical_json.encode('utf-8')).hexdigest()


def _node(left_hex, right_hex):
    return hashlib.sha256(b'\x01' + bytes.fromhex(left_hex) + bytes.fromhex(right_hex)).hexdigest()


def build(leaves):
    """leaves: list of hex strings. Returns (root_hex, proofs) where proofs[i] = [{'s': sibling, 'side': 'L'|'R'}]."""
    if not leaves:
        raise ValueError('no leaves')
    level = list(leaves)
    paths = [[] for _ in leaves]
    where = list(range(len(leaves)))          # position of each original leaf within the current level
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 == len(level):
                nxt.append(level[i])
                continue
            nxt.append(_node(level[i], level[i + 1]))
        for leaf_no, pos in enumerate(where):
            sib = pos ^ 1
            if sib < len(level):
                paths[leaf_no].append({'s': level[sib], 'side': 'L' if sib < pos else 'R'})
        where = [p // 2 for p in where]
        level = nxt
    return level[0], paths


def verify(leaf_hex, proof, root_hex):
    h = leaf_hex
    for step in proof:
        h = _node(step['s'], h) if step['side'] == 'L' else _node(h, step['s'])
    return h == root_hex


def verify_bundle(bundle):
    """Everything a verifier can check without us. They must still read the root from the chain themselves."""
    canon = canonical(bundle['record'])
    leaf = leaf_hash(bundle['salt'], canon)
    return leaf == bundle['leaf'] and verify(leaf, bundle['proof'], bundle['root'])