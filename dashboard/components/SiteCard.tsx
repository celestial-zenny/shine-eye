import { fileUrl, type Site } from "@/lib/data";
import { formatDate } from "@/lib/format";
import { Domain, SuspectUrl } from "./Domain";
import { ScoreMeter, StatusBadge } from "./StatusBadge";

/** One scanned suspect site: screenshot, verdict and the kit fingerprint behind its campaign grouping. */
export function SiteCard({ site, headingLevel = 3 }: { site: Site; headingLevel?: 2 | 3 }) {
  const Heading = `h${headingLevel}` as const;
  return (
    <article className="site-card">
      <Heading className="card-title">
        <Domain host={site.host} masked={site.masked} />
      </Heading>
      <p className="site-meta">
        <StatusBadge status={site.status} /> <ScoreMeter label="Page risk" value={site.risk_score} />
      </p>
      {site.thumbnail_path ? (
        <img
          className="shot"
          src={fileUrl(site.thumbnail_path)}
          width={640}
          height={400}
          loading="lazy"
          decoding="async"
          alt={`Screenshot of the top of ${site.host}, taken by ShineEye's scanner`}
        />
      ) : (
        <p className="shot-missing">No screenshot has been synced for this site yet.</p>
      )}
      <dl className="facts">
        <dt>Address</dt>
        <dd>{site.masked ? "Hidden until a reviewer confirms this site" : <SuspectUrl url={site.url} />}</dd>
        {site.title && (<><dt>Page title</dt><dd translate="no">{site.title}</dd></>)}
        <dt>Scanned</dt>
        <dd>{formatDate(site.scanned_at)}</dd>
        {site.screenshot_path && (
          <>
            <dt>Full screenshot</dt>
            <dd>
              <a href={fileUrl(site.screenshot_path)}>PNG image</a>{" "}
              <span className="hash">SHA-256 {site.screenshot_sha256?.slice(0, 16)}…</span>
            </dd>
          </>
        )}
      </dl>
      <details className="fingerprint">
        <summary>Kit fingerprint</summary>
        <dl className="facts">
          <dt>HTML structure</dt>
          <dd><code>{site.html_hash}</code> ({site.html_tag_count} tags)</dd>
          <dt>Favicon hash (mmh3)</dt>
          <dd>{site.favicon_hash === null ? "none" : <code>{site.favicon_hash}</code>}</dd>
          <dt>Scripts</dt>
          <dd><HashList values={site.script_hashes} /></dd>
          <dt>Stylesheets</dt>
          <dd><HashList values={site.style_hashes} /></dd>
          <dt>Form fields</dt>
          <dd>{site.form_fields.length ? site.form_fields.join(", ") : "none"}</dd>
          <dt>Form sends to</dt>
          <dd>{site.form_actions.length ? <HashList values={site.form_actions} /> : "the same page"}</dd>
        </dl>
      </details>
    </article>
  );
}

function HashList({ values }: { values: string[] }) {
  if (!values.length) return <>none</>;
  return (
    <ul className="hashes">
      {values.map((v) => <li key={v}><code>{v}</code></li>)}
    </ul>
  );
}
