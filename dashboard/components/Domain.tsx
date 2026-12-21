import { domainParts, hostAndPath } from "@/lib/format";

/**
 * A suspect domain shown defanged (inec-pvc[.]xyz) so it is never a working link, even when copied.
 * The brackets are hidden from screen readers, which read the plain domain.
 */
export function Domain({ host, masked = false }: { host: string; masked?: boolean }) {
  if (masked || host.includes("•")) {
    // Not reviewed yet: only the first letters and the ending are public, and they are not a link either.
    return (
      <span className="domain domain-masked" translate="no">
        <span aria-hidden="true">{host}</span>
        <span className="visually-hidden">Address hidden until a reviewer confirms it, ending {host.split("•").pop()}</span>
      </span>
    );
  }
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
