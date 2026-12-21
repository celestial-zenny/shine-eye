# Evidence ledger: public keys and anchored checkpoints

- `keys/<key_id>.pub`: the Ed25519 public keys that sign ShineEye's ledger checkpoints (base64 of the
  32 raw bytes; the key id is the first 16 hex digits of its SHA-256). Old keys stay here after a key
  is rotated, so old checkpoints still verify. The private key is only in Azure Key Vault
  (`SHINEEYE_LEDGER_SIGNING_KEY`) and on the team lead's laptop.
- `checkpoints/YYYY-MM-DD.json`: the newest signed checkpoint on that day, committed by the daily
  `ledger-anchor` workflow from the public `ledger_checkpoints` table.

Check them: `shineeye ledger verify --db shineeye_hits.db --checkpoints ledger/checkpoints`.
How the ledger works: `shineeye_hunter/ledger/__init__.py` and the dashboard's /verify page.
