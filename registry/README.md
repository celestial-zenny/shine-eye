# Signed official list: public keys

`keys/<key_id>.pub` holds the Ed25519 public keys that sign the dashboard's `/registry.json`, as
`/registry.json.sig` (base64 of the 32 raw bytes; the key id is the first 16 hex digits of its SHA-256).
This key is separate from the evidence-ledger key. Its private half is never in the repository: Ekuma
keeps it offline and signs with `shineeye registry sign` after every change to
`shineeye_hunter/data/official_domains.yaml`.

Check a published copy:

```bash
shineeye registry verify https://<dashboard>/registry.json
```

`tests/test_registry.py` fails when `dashboard/public/registry.json` differs from the YAML, or when a
committed `registry.json.sig` no longer matches it, so a changed list cannot ship with a stale signature.
