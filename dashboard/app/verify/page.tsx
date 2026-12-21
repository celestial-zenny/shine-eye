import type { Metadata } from "next";

import { DataNotice } from "@/components/DataNotice";
import { getLatestCheckpoint } from "@/lib/data";
import { formatDateTime } from "@/lib/format";
import { canonical } from "@/lib/site";

export const revalidate = 60;
export const metadata: Metadata = {
  title: "Verify our evidence: the signed ledger",
  description:
    "Every flag, review and evidence pack ShineEye makes is written to a hash-chained ledger, signed every six " +
    "hours. How to check an evidence pack against it yourself.",
  alternates: canonical("/verify"),
};

const REPO = "https://github.com/celestial-zenny/shine-eye";

export default async function VerifyPage() {
  const latest = await getLatestCheckpoint();
  const cp = latest.ok ? latest.data : null;
  return (
    <>
      <h1>Verify our evidence</h1>
      <p className="explain">
        Every change ShineEye makes about a website is written to an evidence ledger: an address flagged, dismissed or
        restored, a reviewer&apos;s decision, an evidence pack built, a report sent, a site taken down, a change to the
        official list. Each entry holds the SHA-256 of the entry before it, so no entry can be edited, removed or
        slipped in later without breaking every entry after it.
      </p>

      <section aria-labelledby="latest-title">
        <h2 id="latest-title">Newest signed checkpoint</h2>
        {!latest.ok ? (
          <DataNotice reason={latest.reason} />
        ) : !cp ? (
          <p>No checkpoint has been published yet. The hunter signs one every six hours once its key is set.</p>
        ) : (
          <dl className="facts">
            <dt>Signed at</dt><dd>{formatDateTime(cp.ts)}</dd>
            <dt>Ledger entry</dt><dd>{cp.seq}</dd>
            <dt>Entry SHA-256</dt><dd className="hash" translate="no">{cp.entry_hash}</dd>
            <dt>Key id</dt><dd className="hash" translate="no">{cp.key_id}</dd>
            <dt>Public key (Ed25519)</dt>
            <dd className="hash" translate="no">
              {cp.public_key ?? "see the repository"} (also <a href={`${REPO}/tree/main/ledger/keys`}>ledger/keys/{cp.key_id}.pub</a>)
            </dd>
            <dt>Signature</dt><dd className="hash" translate="no">{cp.signature}</dd>
          </dl>
        )}
        <p>
          A copy of the newest checkpoint is committed to the public repository once a day, in{" "}
          <a href={`${REPO}/tree/main/ledger/checkpoints`}>ledger/checkpoints</a>. Git&apos;s history then shows that
          the checkpoint existed by that date, and the workflow that commits it never holds the signing key.
        </p>
      </section>

      <section aria-labelledby="how-title">
        <h2 id="how-title">Check an evidence pack yourself</h2>
        <ol>
          <li>Compute the SHA-256 of the pack PDF: <code>sha256sum pack.pdf</code> (Linux) or{" "}
            <code>shasum -a 256 pack.pdf</code> (Mac).</li>
          <li>Section 9 of the pack names the ledger head when it was built. The pack&apos;s own entry comes right
            after it: kind <code>pack_created</code>, with your SHA-256 in its payload.</li>
          <li>Ask the team for the ledger export from that day (<code>shineeye ledger export</code>; it holds no
            personal data), then run <code>shineeye ledger verify</code>. It checks every link in the chain, every
            signature against the public key above, and that each signed checkpoint matches the chain.</li>
          <li>Compare the checkpoint after the pack&apos;s entry with the one in git for that day. If they match, the
            pack existed, unchanged, by then.</li>
        </ol>
      </section>

      <section aria-labelledby="why-title">
        <h2 id="why-title">How this protects evidence</h2>
        <p>
          A registrar, a host or INEC may ask months later whether a takedown request was justified, or whether a
          site was confirmed before it was reported. The ledger answers that without trusting us: a reviewer cannot
          quietly change a decision afterwards, and nobody can add a confirmation that was not there. Reviewers appear
          as R1, R2 and so on; their names, and anything about the people who check links, are never in the ledger.
        </p>
      </section>
    </>
  );
}
