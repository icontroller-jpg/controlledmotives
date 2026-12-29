#!/usr/bin/env python3
"""Check a provenance proof bundle with nothing but the Python standard library.

    python verify_proof.py provenance-proof.json

This confirms the record matches the leaf and the leaf belongs to the root. You must still confirm on the chain
(for example on a block explorer, contract -> anchoredAt(root)) that the root was published, and when.
"""
import hashlib
import json
import sys


def sha(b):
    return hashlib.sha256(b).hexdigest()


def main(path):
    b = json.load(open(path, encoding='utf-8'))
    canon = json.dumps(b['record'], sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    leaf = sha(b'\x00' + bytes.fromhex(b['salt']) + canon.encode('utf-8'))
    ok_leaf = leaf == b['leaf']
    h = leaf
    for step in b['proof']:
        s = bytes.fromhex(step['s'])
        h = sha(b'\x01' + s + bytes.fromhex(h)) if step['side'] == 'L' else sha(b'\x01' + bytes.fromhex(h) + s)
    ok_root = h == b['root']
    print('record matches leaf:   ', 'YES' if ok_leaf else 'NO')
    print('leaf is under the root:', 'YES' if ok_root else 'NO')
    print('root to look up on chain: 0x' + b['root'])
    print('contract:', b.get('contract'), '· chain id:', b.get('chain_id'), '· tx:', b.get('tx_hash'))
    return 0 if ok_leaf and ok_root else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))