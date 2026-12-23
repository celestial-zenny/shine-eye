"use server";

// Server functions for /review. Next.js checks that each call comes from this site (Origin header),
// and every database call runs with the reviewer's own token, so row level security has the last word.

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import {
  EMAIL_COOKIE, SESSION_COOKIE, cleanCode, cleanDomain, cleanEmail, cleanSiteId, dismiss, queueAction, restore,
  reviewConfig, sendCode, verifyCode,
} from "@/lib/review";
import type { CodeResult } from "@/lib/review";

const secure = process.env.NODE_ENV === "production";

function done(message: string): never {
  redirect(`/review?m=${message}`);
}

async function session(): Promise<string> {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) done("signed-out");
  return token;
}

export async function requestCode(form: FormData) {
  const cfg = reviewConfig();
  const email = cleanEmail(form.get("email"));
  if (!cfg || !email) done("bad-email");
  // Same answer whether or not the address has an account, so the form can't be used to find reviewers.
  // Only the email limit is reported, because it is the same for every address.
  const result = await sendCode(cfg, email).catch((): CodeResult => "failed");
  if (result === "busy") done("too-many");
  (await cookies()).set(EMAIL_COOKIE, email, { httpOnly: true, secure, sameSite: "strict", path: "/review", maxAge: 900 });
  done("code-sent");
}

/** Back to step 1: forget the address the code was sent to. */
export async function changeEmail() {
  (await cookies()).delete({ name: EMAIL_COOKIE, path: "/review" });
  redirect("/review");
}

export async function signIn(form: FormData) {
  const cfg = reviewConfig();
  const jar = await cookies();
  const email = cleanEmail(jar.get(EMAIL_COOKIE)?.value);
  const code = cleanCode(form.get("code"));
  if (!cfg || !email) done("start-again");
  if (!code) done("bad-code");
  const result = await verifyCode(cfg, email, code).catch(() => null);
  if (!result) done("bad-code");
  jar.delete({ name: EMAIL_COOKIE, path: "/review" });
  jar.set(SESSION_COOKIE, result.access_token, {
    httpOnly: true, secure, sameSite: "strict", path: "/review", maxAge: Math.min(result.expires_in, 3600),
  });
  done("signed-in");
}

export async function signOut() {
  const jar = await cookies();
  jar.delete({ name: SESSION_COOKIE, path: "/review" });
  jar.delete({ name: EMAIL_COOKIE, path: "/review" });
  done("signed-out");
}

async function act(fn: () => Promise<void>, ok: string, failed: string): Promise<never> {
  let message = ok;
  try {
    await fn();
  } catch (error) {
    console.error(`review action: ${error}`);
    message = String(error).includes("HTTP 409") ? "already-confirmed" : failed;
  }
  done(message);
}

export async function reviewSite(form: FormData) {
  const cfg = reviewConfig();
  const token = await session();
  const id = cleanSiteId(form.get("site"));
  const action = form.get("action") === "reject" ? "reject" : form.get("action") === "confirm" ? "confirm" : null;
  if (!cfg || !id || !action) done("failed");
  await act(() => queueAction(cfg, token, id, action), action === "confirm" ? "confirm-queued" : "reject-queued", "failed");
}

export async function dismissDomain(form: FormData) {
  const cfg = reviewConfig();
  const token = await session();
  const domain = cleanDomain(form.get("domain"));
  if (!cfg || !domain) done("failed");
  await act(() => dismiss(cfg, token, domain), "dismissed", "failed");
}

export async function restoreDomain(form: FormData) {
  const cfg = reviewConfig();
  const token = await session();
  const domain = cleanDomain(form.get("domain"));
  if (!cfg || !domain) done("failed");
  await act(() => restore(cfg, token, domain), "restored", "failed");
}
