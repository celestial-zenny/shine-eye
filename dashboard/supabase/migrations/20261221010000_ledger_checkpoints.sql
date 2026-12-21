-- Signed checkpoints of the hunter's evidence ledger. Public, so anyone can check them.
--
-- The ledger itself (one row per flag, dismissal, review, pack...) stays in the hunter's SQLite: its
-- subjects may name addresses nobody has reviewed. A checkpoint is the Ed25519 signature over
-- (seq, entry_hash, ts, key_id) of the newest entry at that time. `shineeye sync` upserts them every
-- run (keyed by seq); the daily `ledger-anchor` GitHub workflow copies the newest one into git.

create table public.ledger_checkpoints (
  seq         bigint primary key,
  entry_hash  text not null check (entry_hash ~ '^[0-9a-f]{64}$'),
  ts          timestamptz not null,
  key_id      text not null check (key_id ~ '^[0-9a-f]{16}$'),
  signature   text not null,           -- base64 Ed25519 signature
  public_key  text                     -- base64 raw public key; also in ledger/keys/<key_id>.pub in the repo
);

alter table public.ledger_checkpoints enable row level security;
create policy "public read" on public.ledger_checkpoints for select to anon, authenticated using (true);
revoke all on public.ledger_checkpoints from anon, authenticated;
grant select on public.ledger_checkpoints to anon, authenticated;
