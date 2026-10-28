import { domainParts, hostAndPath } from "@/lib/format";

/**
 * A suspect domain shown defanged (inec-pvc[.]xyz) so it is never a working link, even when copied.
 * The brackets are hidden from screen readers, which read the plain domain.
 */
export function Domain({ host }: { host: string }) {
  const parts = domainParts(host);
  return (
    <span className="domain" translate="no">
      {parts.map((part, i) => (
        <span key={i}>
          {i > 0 && (
            <>
              <span aria-hidden="true">[</span>.<span aria-hidden="true">]</span>
            </>
          )}
          {part}
        </span>
      ))}
    </span>
  );
}

/** A suspect URL without its scheme: defanged host plus path. */
export function SuspectUrl({ url }: { url: string }) {
  const { host, path } = hostAndPath(url);
  return (
    <span className="suspect-url" translate="no">
      <Domain host={host} />
      {path}
    </span>
  );
}
