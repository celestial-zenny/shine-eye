import Link from "next/link";

export default function NotFound() {
  return (
    <>
      <h1>Page not found</h1>
      <p>
        There is nothing at this address. Go back to the <Link href="/" prefetch={false}>overview</Link> or the list of{" "}
        <Link href="/campaigns" prefetch={false}>campaigns</Link>.
      </p>
    </>
  );
}
