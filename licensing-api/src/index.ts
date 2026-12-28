import { isCoordinatedBridgeRequest } from './economysuite-bridge-coordinator';
export { EconomyBridgeCoordinator } from './economysuite-bridge-coordinator';
import { AUTH_PATHS, accountEnv, requestProduct, sessionCookieName, csrfCookieName, retiredAccountLocation, isMinecraftHost, legacyMinecraftLocation } from './portal-domains';
import { pantheonAuthBrand } from './pantheon-brand';
/**
 * LongJumpReplay licensing API.
 *
 *   POST /api/stripe/webhook          Stripe -> licence creation and sync
 *   POST /api/license/request-code    email -> verification code sent
 *   POST /api/license/verify-code     email + code -> short-lived grant
 *   POST /api/license/activate        grant + machine -> signed authorization
 *   POST /api/license/verify          refresh an authorization
 *   POST /api/license/deactivate-device
 *   GET  /health
 *
 * Documented in docs/LICENSE_SYSTEM.md.
 */

import { PRODUCT_ID, licenseTypeForPrice, rateLimits, settings } from "./config";
import { additionalComputerPrices, additionalComputerTotalCzk, eligibleAdditionalComputerOffers, LIFETIME_MAX_DEVICES } from "./additional-computers";
import type { Env, LicenseType } from "./config";
import {
  generateToken,
  generateActivationKey,
  normalizeActivationKey,
  encryptActivationKey,
  decryptActivationKey,
  generateVerificationCode,
  hashCode,
  hashPassword,
  randomId,
  sha256,
  signAuthorization,
  timingSafeEqual,
  verifyPassword,
  verifyPasswordAgainstDummy,
} from "./crypto";
import {
  activateDevice,
  applyAdditionalComputerPurchase,
  activeDeviceCount,
  claimStripeEvent,
  createPortalSession,
  createLicense,
  deactivateDevice,
  deactivateDeviceForCustomer,
  deleteDeactivatedDeviceForCustomer,
  deviceDetailsForCustomer,
  findActivationKeyByLicense,
  findActivationKeyByVerifier,
  findActivatableLicense,
  findCustomerByEmail,
  findCustomerById,
  findDevice,
  findLicenseById,
  findLicenseBySubscription,
  findPortalSession,
  findPasswordCredential,
  createPasswordCredential,
  updatePasswordCredential,
  findPortalProfile,
  savePortalProfile,
  invalidatePortalRegistrationChallenges,
  createPortalRegistrationChallenge,
  findLatestPortalRegistrationChallenge,
  findPortalRegistrationChallengeBySetupToken,
  incrementPortalRegistrationAttempts,
  markPortalRegistrationVerified,
  completePortalRegistrationChallenge,
  createPasswordResetCode,
  invalidatePasswordResetCodes,
  findLatestPasswordResetCode,
  incrementPasswordResetAttempts,
  consumePasswordResetCode,
  listDevicesForCustomer,
  listLicensesForCustomer,
  logEvent,
  markStripeEventFailed,
  markStripeEventProcessed,
  normaliseEmail,
  now,
  rateLimit,
  recordDeviceActivity,
  rotateActivationKey,
  saveActivationKey,
  setLicenseStatus,
  touchDevice,
  touchPortalSession,
  upsertCustomer,
  revokePortalSession,
  revokePortalSessionsForCustomer,
  purgeOldDeviceActivity,
} from "./db";
import type { DeviceMetadata } from "./db";
import { EmailDeliveryError, longJumpReplayOrderConfirmationEmail, mailer, sendContactMessage, sendVerificationCode } from "./email";
import {
  ACTIVE_SUBSCRIPTION_STATUSES,
  DEAD_SUBSCRIPTION_STATUSES,
  SignatureError,
  stripeApi,
  verifySignature,
} from "./stripe";
import type { StripeEvent } from "./stripe";
import { portalPageRoute } from "./portal-routing";
import { economySuite } from "./economysuite";
import { LJR_POLICY_VERSIONS, appendLjrOrderEvent, createLjrOrder, findLjrOrderById, findLjrOrderByIdempotency, findLjrOrderByPaymentIntent, findLjrOrderBySession, listLjrOrdersForCustomer, publicLjrOrder, updateLjrOrder, updateLjrOrderCheckout } from "./ljr-purchases";

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const MACHINE_PATTERN = /^[A-Za-z0-9_-]{16,128}$/;
const MAX_BODY_BYTES = 16_384;
const PASSWORD_MIN_LENGTH = 12;
const PASSWORD_MAX_LENGTH = 128;
const SETUP_TOKEN_TTL_SECONDS = 15 * 60;
const CONTACT_ORIGINS = new Set(["https://tomaspisar.cz", "https://novaryn.cz", "https://www.novaryn.cz"]);

function acceptsContactOrigin(request: Request): boolean {
  const origin = request.headers.get("Origin");
  return origin === null || CONTACT_ORIGINS.has(origin);
}
const CONTACT_TOPICS = new Set(["support", "licence", "club", "bug", "feedback", "general"]);
const LJR_TAX_NOTICE = "[[VAT_TREATMENT]] — daňové zacházení potvrďte před zveřejněním prodeje.";
const LJR_SUPPORT_EMAIL = "info@tomaspisar.cz";

function json(data: unknown, status = 200, headers?: HeadersInit): Response {
  const responseHeaders = new Headers({
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
  });
  new Headers(headers).forEach((value, key) => responseHeaders.set(key, value));
  return new Response(JSON.stringify(data), {
    status,
    headers: responseHeaders,
  });
}

/** User-facing errors only. Never leaks table names, SQL or stack traces. */
function fail(code: string, message: string, status = 400): Response {
  return json({ error: code, message }, status);
}

function emailDeliveryFailure(error: unknown): Response {
  if (error instanceof EmailDeliveryError && error.providerStatus === 422) {
    return fail(
      "email_provider_restricted",
      "Email delivery is not enabled for this address yet. The account email service needs a verified sending domain before new accounts can be registered.",
      503,
    );
  }
  return fail("email_failed", "Could not send the verification email. Please try again shortly.", 502);
}

class InvalidJsonError extends Error {}

async function readJson(request: Request): Promise<Record<string, unknown>> {
  const text = await request.text();
  if (text.length > MAX_BODY_BYTES) throw new InvalidJsonError("request too large");
  let parsed: unknown;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new InvalidJsonError("invalid json");
  }
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new InvalidJsonError("JSON object required");
  }
  return parsed as Record<string, unknown>;
}

function str(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function clientKey(request: Request): string {
  return request.headers.get("CF-Connecting-IP") ?? "unknown";
}

function bounded(value: unknown, max: number): string | null {
  const result = str(value);
  return result ? result.slice(0, max) : null;
}

function deviceMetadata(data: Record<string, unknown>): DeviceMetadata {
  return {
    appVersion: bounded(data.app_version, 40),
    osVersion: bounded(data.os_version, 160),
    architecture: bounded(data.architecture, 40),
  };
}

function clientNetwork(request: Request): { ipAddress: string | null; country: string | null } {
  const cf = request.cf as { country?: string } | undefined;
  return {
    ipAddress: bounded(request.headers.get("CF-Connecting-IP"), 64),
    country: bounded(cf?.country ?? request.headers.get("CF-IPCountry"), 2),
  };
}

function portalMutationAllowed(request: Request, env: Env): boolean {
  const origin = request.headers.get("Origin");
  return !origin || origin === env.PORTAL_ORIGIN;
}

function portalCorsHeaders(request: Request, env: Env): Headers {
  const headers = new Headers();
  const origin = request.headers.get("Origin");
  if (origin && origin === env.PORTAL_ORIGIN) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Access-Control-Allow-Credentials", "true");
    headers.set("Access-Control-Allow-Headers", "Content-Type, X-CSRF-Token");
    headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    headers.set("Vary", "Origin");
  }
  return headers;
}

function withPortalCors(response: Response, request: Request, env: Env): Response {
  const headers = new Headers(response.headers);
  portalCorsHeaders(request, env).forEach((value, key) => headers.set(key, value));
  return new Response(response.body, { status: response.status, headers });
}

function contactCorsHeaders(request: Request): Headers {
  const headers = new Headers();
  const origin = request.headers.get("Origin");
  headers.set("Vary", "Origin");
  if (origin && CONTACT_ORIGINS.has(origin)) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Access-Control-Allow-Headers", "Content-Type, X-CSRF-Token");
    headers.set("Access-Control-Allow-Methods", "POST, OPTIONS");
  }
  return headers;
}

function withContactCors(response: Response, request: Request): Response {
  const headers = new Headers(response.headers);
  contactCorsHeaders(request).forEach((value, key) => headers.set(key, value));
  return new Response(response.body, { status: response.status, headers });
}

async function verifyContactTurnstile(request: Request, env: Env, token: string): Promise<boolean> {
  if (!env.CONTACT_TURNSTILE_SECRET) return false;
  const body = new URLSearchParams({
    secret: env.CONTACT_TURNSTILE_SECRET,
    response: token,
    ...(clientKey(request) !== "unknown" ? { remoteip: clientKey(request) } : {}),
  });
  const response = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) return false;
  const result = await response.json() as { success?: boolean; hostname?: string };
  const origin = request.headers.get("Origin");
  if (origin && CONTACT_ORIGINS.has(origin) && origin !== "https://tomaspisar.cz") {
    return result.success === true && result.hostname === new URL(origin).hostname;
  }
  return result.success === true;
}

export async function contact(request: Request, env: Env): Promise<Response> {
  if (!acceptsContactOrigin(request)) return fail("forbidden", "This request is not allowed.", 403);
  let data: Record<string, unknown>;
  try {
    data = await readJson(request);
  } catch {
    return fail("invalid_input", "Complete the form and try again.");
  }

  if (str(data.website)) return fail("invalid_input", "Complete the form and try again.");
  const name = str(data.name);
  const email = str(data.email).toLowerCase();
  const topic = str(data.topic).toLowerCase();
  const message = str(data.message);
  const turnstileToken = str(data.turnstile_token);
  if (name.length < 1 || name.length > 120 || !EMAIL_PATTERN.test(email) || email.length > 254
      || !CONTACT_TOPICS.has(topic) || message.length < 10 || message.length > 5000
      || turnstileToken.length < 1 || turnstileToken.length > 2048) {
    return fail("invalid_input", "Complete the form and try again.");
  }
  const limits = rateLimits(env).contact;
  if (!(await rateLimit(env.DB, `contactip:${clientKey(request)}`, ...limits))) {
    return fail("rate_limited", "Please wait before sending another message.", 429);
  }
  if (!(await rateLimit(env.DB, `contactemail:${await sha256(email)}`, ...limits))) {
    return fail("rate_limited", "Please wait before sending another message.", 429);
  }
  if (!(await verifyContactTurnstile(request, env, turnstileToken))) {
    return fail("verification_failed", "Please complete the security check and try again.", 403);
  }
  await sendContactMessage(env, { name, email, topic, message });
  return json({ sent: true });
}

function portalCookie(env: Env, token: string, maxAge: number): string {
  return `${sessionCookieName(env)}=${encodeURIComponent(token)}; Max-Age=${maxAge}; Path=/; HttpOnly; Secure; SameSite=Lax`;
}

function portalCsrfCookie(env: Env, token: string, maxAge: number): string {
  return `${csrfCookieName(env)}=${encodeURIComponent(token)}; Max-Age=${maxAge}; Path=/; Secure; SameSite=Lax`;
}

function jsonWithPortalSession(env: Env, data: unknown, token: string, csrfToken: string, maxAge: number, status = 200): Response {
  const response = json(data, status);
  response.headers.append("Set-Cookie", portalCookie(env, token, maxAge));
  response.headers.append("Set-Cookie", portalCsrfCookie(env, csrfToken, maxAge));
  return response;
}

function jsonWithClearedPortalSession(env: Env, data: unknown): Response {
  const response = json(data);
  response.headers.append("Set-Cookie", portalCookie(env, "", 0));
  response.headers.append("Set-Cookie", portalCsrfCookie(env, "", 0));
  return response;
}

function csrfToken(request: Request): string | null {
  return request.headers.get("X-CSRF-Token")?.trim() || null;
}

async function portalPasswordMutationAllowed(request: Request, env: Env, tokenHash: string, expectedCsrfHash: string | null): Promise<boolean> {
  if (!portalMutationAllowed(request, env)) return false;
  // Sessions created before the password feature have no CSRF hash. Origin
  // validation remains a backwards-compatible fallback for those sessions.
  if (!expectedCsrfHash) return true;
  const candidate = csrfToken(request);
  return Boolean(candidate && timingSafeEqual(await sha256(candidate), expectedCsrfHash) && tokenHash);
}

function portalToken(request: Request, env: Env): string | null {
  const cookie = request.headers.get("Cookie") ?? "";
  for (const part of cookie.split(";")) {
    const [name, ...value] = part.trim().split("=");
    if (name === sessionCookieName(env)) return decodeURIComponent(value.join("="));
  }
  return null;
}

function portalRedirect(request: Request, location: string): Response {
  return new Response(null, {
    status: 302,
    headers: {
      "Cache-Control": "no-store",
      Location: new URL(location, request.url).toString(),
    },
  });
}

async function portalPage(request: Request, env: Env, path: string): Promise<Response | null> {
  if (request.method !== "GET" && request.method !== "HEAD") return null;
  if (['/economysuite/app.js', '/economysuite/app.css', '/economysuite/pantheon.css', '/economysuite/games.js', '/economysuite/tournament.js'].includes(path)) return env.ASSETS.fetch(request);
  const product = env.PORTAL_PRODUCT;
  if (path === '/economysuite' || path.startsWith('/economysuite/')) {
    if (product !== 'economysuite') return new Response('Not found', { status: 404 });
    const category = path.split('/')[2] || 'overview';
    if (!['overview', 'statistics', 'progress', 'appearance', 'store', 'purchases', 'settings', 'pair', 'games', 'rank', 'tournament', 'tournament-admin'].includes(category) || path.split('/').filter(Boolean).length > 2) return new Response('Not found', { status: 404 });
    const auth = await authenticatedPortal(request, env);
    // Pairing captures a fragment before authentication; the shell is public,
    // while every player data endpoint independently validates ownership.
    if (!auth && !['store', 'pair', 'rank'].includes(category)) return portalRedirect(request, `/login?product=economysuite&next=${encodeURIComponent(path)}`);
    const asset = await env.ASSETS.fetch(new Request(new URL('/economysuite/', request.url), request));
    const headers = new Headers(asset.headers);
    headers.set('Cache-Control', 'no-store');

    return new Response(asset.body, { status: asset.status, headers });
  }
  if (product === 'longjumpreplay' && (path === '/checkout' || path === '/checkout/')) return portalRedirect(request, 'https://tomaspisar.cz/products/long-jump-replay/#buy');
  const isPortalPage = ["/", "/login", "/login/", "/register", "/register/", "/dashboard", "/dashboard/", "/approve/pairing", "/approve/pairing/"].includes(path)
    || path.startsWith("/dashboard/");
  if (!isPortalPage) return null;

  const auth = await authenticatedPortal(request, env);
  if (product === 'economysuite' && (path === '/' || ['/login', '/login/', '/register', '/register/'].includes(path))) {
    if (auth?.credential) {
      const next = new URL(request.url).searchParams.get('next') || '';
      return portalRedirect(request, /^\/economysuite\/(overview|statistics|progress|appearance|store|purchases|settings|pair|games|rank|tournament|tournament-admin)$/.test(next) ? next : '/economysuite/overview');
    }
    if (path === '/') return portalRedirect(request, '/login');
    const asset = await env.ASSETS.fetch(new Request(new URL(path.startsWith('/register') ? '/register/' : '/login/', request.url), request));
    return pantheonAuthBrand(new Response(asset.body, { status: asset.status, headers: { ...Object.fromEntries(asset.headers), 'Cache-Control': 'no-store' } }));
  }
  if (product === 'economysuite') return new Response('Not found', { status: 404 });
  const route = portalPageRoute(path, Boolean(auth), Boolean(auth?.requiresSetup));
  if (!route) return null;
  if (route.kind === "redirect") return portalRedirect(request, route.location);

  const assetUrl = new URL(route.assetPath, request.url);
  const assetResponse = await env.ASSETS.fetch(new Request(assetUrl, request));
  const headers = new Headers(assetResponse.headers);
  headers.set("Cache-Control", "no-store");

  return new Response(assetResponse.body, {
    status: assetResponse.status,
    statusText: assetResponse.statusText,
    headers,
  });
}

/* ------------------------------------------------------------------ Stripe */

function priceIdFromSession(session: Record<string, any>): string | null {
  const item = session?.line_items?.data?.[0];
  return item?.price?.id ?? null;
}

async function handleAdditionalComputerCheckout(env: Env, event: StripeEvent): Promise<void> {
  const session = event.data.object;
  if (session.payment_status !== "paid") {
    await logEvent(env.DB, "additional_computers_payment_not_confirmed", null, { session: session.id, payment_status: session.payment_status ?? null });
    return;
  }
  const metadata = session.metadata ?? {};
  const customerId = typeof metadata.customer_id === "string" ? metadata.customer_id : "";
  const licenseId = typeof metadata.license_id === "string" ? metadata.license_id : "";
  const quantity = Number.parseInt(String(metadata.quantity ?? ""), 10);
  const customer = await findCustomerById(env.DB, customerId);
  const license = await findLicenseById(env.DB, licenseId);
  if (!customer || !license || license.customer_id !== customerId || license.type !== "lifetime" || license.status !== "active" || !Number.isInteger(quantity) || quantity < 1 || license.max_devices >= LIFETIME_MAX_DEVICES) {
    await logEvent(env.DB, "additional_computers_rejected", licenseId || null, { session: session.id, reason: "ownership, status, type, or capacity" });
    return;
  }
  let prices: number[];
  try { prices = additionalComputerPrices(quantity, license.max_devices); } catch {
    await logEvent(env.DB, "additional_computers_rejected", license.id, { session: session.id, reason: "invalid quantity" });
    return;
  }
  const expectedAmount = additionalComputerTotalCzk(quantity, license.max_devices) * 100;
  if (session.amount_total !== expectedAmount || String(session.currency ?? "").toLowerCase() !== "czk") {
    await logEvent(env.DB, "additional_computers_rejected", license.id, { session: session.id, reason: "amount mismatch" });
    return;
  }
  const result = await applyAdditionalComputerPurchase(env.DB, {
    stripeSessionId: session.id,
    stripePaymentIntentId: session.payment_intent ?? null,
    customerId,
    licenseId,
    quantity,
    amount: expectedAmount,
    currency: "czk",
  });
  if (result.duplicate) return;
  await logEvent(env.DB, result.applied ? "additional_computers_purchased" : "additional_computers_rejected", license.id, {
    quantity, amount: expectedAmount, currency: "czk", stripe_session_id: session.id,
    stripe_payment_intent_id: session.payment_intent ?? null, resulting_max_devices: result.resultingMaxDevices,
    reason: result.applied ? undefined : "capacity reached during processing",
  });
}
async function handleCheckoutCompleted(env: Env, event: StripeEvent): Promise<void> {
  const session = event.data.object;
  if (session.metadata?.purchase_type === 'economysuite_currency') return;
  if (session.metadata?.purchase_type === "longjumpreplay_license") { await handleLjrCheckoutCompleted(env, event); return; }
  if (session.metadata?.purchase_type === "additional_computers") { await handleAdditionalComputerCheckout(env, event); return; }
  const email: string =
    session.customer_details?.email ?? session.customer_email ?? "";
  if (!EMAIL_PATTERN.test(email)) {
    await logEvent(env.DB, "license_creation_failed", null, { reason: "no usable email", session: session.id });
    return;
  }

  // The session in the event payload usually omits line items, so read the
  // price back from Stripe rather than guessing the product.
  let priceId = priceIdFromSession(session);
  if (!priceId && env.STRIPE_SECRET_KEY && session.id) {
    try {
      const items = await stripeApi(env.STRIPE_SECRET_KEY).getCheckoutLineItems(session.id);
      priceId = items[0]?.price?.id ?? null;
    } catch {
      priceId = null;
    }
  }

  let type: LicenseType | null = licenseTypeForPrice(env, priceId);
  if (!type && session.mode === "subscription") type = "subscription";
  if (!type && session.mode === "payment") type = "lifetime";
  if (!type) {
    // Unmapped price and unusable mode: flag rather than guess.
    await logEvent(env.DB, "license_creation_failed", null, {
      reason: "unmapped price",
      price: priceId,
      session: session.id,
    });
    return;
  }

  const subscriptionId: string | null = session.subscription ?? null;
  if (subscriptionId) {
    const existing = await findLicenseBySubscription(env.DB, subscriptionId);
    if (existing) return; // already provisioned by an earlier event
  }

  let periodEnd: number | null = null;
  if (type === "subscription" && subscriptionId && env.STRIPE_SECRET_KEY) {
    try {
      const subscription = await stripeApi(env.STRIPE_SECRET_KEY).getSubscription(subscriptionId);
      periodEnd = subscription.current_period_end ?? null;
    } catch {
      periodEnd = null;
    }
  }

  const customer = await upsertCustomer(env.DB, email, session.customer ?? null);
  const license = await createLicense(env.DB, {
    customerId: customer.id,
    type,
    maxDevices: settings(env).maxDevices,
    stripeCustomerId: session.customer ?? null,
    stripeSubscriptionId: subscriptionId,
    stripePriceId: priceId,
    currentPeriodEnd: periodEnd,
  });
  await logEvent(env.DB, "license_created", license.id, { type, session: session.id });
}

async function handleSubscriptionChange(env: Env, event: StripeEvent): Promise<void> {
  const subscription = event.data.object;
  const license = await findLicenseBySubscription(env.DB, subscription.id);
  if (!license) return;

  const status: string = subscription.status ?? "";
  const periodEnd: number | null = subscription.current_period_end ?? null;

  if (ACTIVE_SUBSCRIPTION_STATUSES.has(status)) {
    await setLicenseStatus(env.DB, license.id, "active", periodEnd);
    await logEvent(env.DB, "stripe_sync", license.id, { status, result: "active" });
    return;
  }
  if (DEAD_SUBSCRIPTION_STATUSES.has(status)) {
    const deactivatedDevices = await setLicenseStatus(env.DB, license.id, "inactive", periodEnd);
    await logEvent(env.DB, "subscription_cancelled", license.id, {
      status,
      deactivated_devices: deactivatedDevices,
    });
    return;
  }
  await logEvent(env.DB, "stripe_sync", license.id, { status, result: "unchanged" });
}

async function handleWebhook(request: Request, env: Env): Promise<Response> {
  const payload = await request.text();
  try {
    await verifySignature(payload, request.headers.get("Stripe-Signature"), env.STRIPE_WEBHOOK_SECRET);
  } catch (error) {
    if (error instanceof SignatureError) return fail("invalid_signature", "Signature verification failed", 400);
    throw error;
  }

  let event: StripeEvent;
  try {
    event = JSON.parse(payload) as StripeEvent;
  } catch {
    return fail("invalid_payload", "Invalid JSON", 400);
  }
  if (!event?.id || !event?.type) return fail("invalid_payload", "Not a Stripe event", 400);

  // Stripe retries until it gets a 2xx, so the same event can arrive twice.
  if (!(await claimStripeEvent(env.DB, event.id, event.type))) {
    return json({ duplicate: event.id });
  }

  try {
  switch (event.type) {
    case "checkout.session.completed":
    case "checkout.session.async_payment_succeeded":
      await handleCheckoutCompleted(env, event);
      break;
    case "checkout.session.async_payment_failed": {
      const session = event.data.object;
      if (session.metadata?.purchase_type === "longjumpreplay_license") {
        const order = (session.metadata?.order_id && await findLjrOrderById(env.DB, String(session.metadata.order_id))) || await findLjrOrderBySession(env.DB, session.id);
        if (order) { await updateLjrOrder(env.DB, order.id, { status: "payment_failed" }); await appendLjrOrderEvent(env.DB, order.id, event.type, event.id); }
      }
      break;
    }
    case "customer.subscription.created":
    case "customer.subscription.updated":
    case "customer.subscription.deleted":
    case "customer.subscription.paused":
    case "customer.subscription.resumed":
      await handleSubscriptionChange(env, event);
      break;
    case "invoice.payment_succeeded":
    case "invoice.payment_failed": {
      const subscriptionId = event.data.object.subscription;
      if (subscriptionId && env.STRIPE_SECRET_KEY) {
        try {
          const subscription = await stripeApi(env.STRIPE_SECRET_KEY).getSubscription(subscriptionId);
          await handleSubscriptionChange(env, {
            ...event,
            data: { object: subscription },
          });
        } catch {
          /* transient Stripe read failure; the next subscription event will resync */
        }
      }
      break;
    }
    case "charge.refunded":
    case "charge.refund.updated":
    case "charge.dispute.created":
    case "charge.dispute.updated":
    case "charge.dispute.closed":
      await handleLjrFinancialEvent(env, event);
      break;
    default:
      break; // subscribed-to-but-unhandled types are acknowledged, not errors
  }
  await markStripeEventProcessed(env.DB, event.id);
  } catch (error) {
    await markStripeEventFailed(env.DB, event.id, error instanceof Error ? error.message : "webhook processing failed");
    throw error;
  }

  return json({ received: event.id });
}

/* ------------------------------------------------------- Activation flow */

type VerificationPurpose = "activation" | "portal";

async function createEmailOnlyCode(
  env: Env,
  email: string,
  purpose: VerificationPurpose,
): Promise<string> {
  const customer = await upsertCustomer(env.DB, email, null);
  await env.DB.prepare(
    "UPDATE portal_login_codes SET used_at = ? WHERE customer_id = ? AND purpose = ? AND used_at IS NULL",
  )
    .bind(now(), customer.id, purpose)
    .run();

  const code = generateVerificationCode();
  const timestamp = now();
  await env.DB.prepare(
    `INSERT INTO portal_login_codes
       (id, customer_id, email, purpose, code_hash, created_at, expires_at, attempt_count)
     VALUES (?, ?, ?, ?, ?, ?, ?, 0)`,
  )
    .bind(
      randomId("pc"),
      customer.id,
      email,
      purpose,
      await hashCode(env.VERIFICATION_PEPPER, code),
      timestamp,
      timestamp + settings(env).verificationCodeTtlSeconds,
    )
    .run();
  return code;
}

export async function requestCode(request: Request, env: Env, purpose: VerificationPurpose = "activation"): Promise<Response> {
  const cfg = settings(env);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  if (!EMAIL_PATTERN.test(email)) return fail("invalid_email", "Enter a valid email address.");

  if (!(await rateLimit(env.DB, `code:${email}`, ...rateLimits(env).requestCode))) {
    return fail("rate_limited", "Too many code requests. Try again later.", 429);
  }
  if (!(await rateLimit(env.DB, `codeip:${clientKey(request)}`, ...rateLimits(env).requestCode))) {
    return fail("rate_limited", "Too many code requests. Try again later.", 429);
  }

  const generic = json({
    sent: true,
    expires_in_minutes: Math.floor(cfg.verificationCodeTtlSeconds / 60),
  });

  if (purpose === "portal") {
    // Portal login is for registered customer rows only. Do not create a
    // customer or a login code for an unknown address; the generic response
    // prevents account enumeration while verification still fails closed.
    const customer = await findCustomerByEmail(env.DB, email);
    if (!customer) {
      await logEvent(env.DB, "portal_login_requested", null, { result: "generic" });
      return generic;
    }
    try {
      const code = await createEmailOnlyCode(env, email, purpose);
      await sendVerificationCode(env, email, code, Math.floor(cfg.verificationCodeTtlSeconds / 60), purpose);
      await logEvent(env.DB, "portal_login_requested", null, { result: "sent" });
    } catch (error) {
      await logEvent(env.DB, "portal_login_requested", null, { result: "send failed" });
      console.error("portal login email send failed", error instanceof Error ? error.message : "unknown");
      return emailDeliveryFailure(error);
    }
    return generic;
  }

  const license = await findActivatableLicense(env.DB, email);

  // Activation stays indistinguishable for licensed and unlicensed addresses,
  // so this endpoint cannot reveal who has bought the software.
  if (!license) {
    try {
      const code = await createEmailOnlyCode(env, email, purpose);
      await sendVerificationCode(env, email, code, Math.floor(cfg.verificationCodeTtlSeconds / 60), purpose);
      await logEvent(env.DB, "verification_requested", null, { result: "sent before purchase" });
    } catch (error) {
      await logEvent(env.DB, "verification_requested", null, { result: "send failed" });
      console.error("activation email send failed", error instanceof Error ? error.message : "unknown");
      return emailDeliveryFailure(error);
    }
    return generic;
  }

  // A new code invalidates any earlier unused one.
  await env.DB.prepare(
    "UPDATE verification_codes SET used_at = ? WHERE license_id = ? AND purpose = ? AND used_at IS NULL",
  )
    .bind(now(), license.id, purpose)
    .run();

  const code = generateVerificationCode();
  const timestamp = now();
  await env.DB.prepare(
    `INSERT INTO verification_codes (id, license_id, email, purpose, code_hash, created_at, expires_at, attempt_count)
     VALUES (?, ?, ?, ?, ?, ?, ?, 0)`,
  )
    .bind(
      randomId("vc"),
      license.id,
      email,
      purpose,
      await hashCode(env.VERIFICATION_PEPPER, code),
      timestamp,
      timestamp + cfg.verificationCodeTtlSeconds,
    )
    .run();

  try {
    await sendVerificationCode(env, email, code, Math.floor(cfg.verificationCodeTtlSeconds / 60), purpose);
    await logEvent(env.DB, "verification_requested", license.id, { result: "sent" });
  } catch (error) {
    await logEvent(env.DB, "verification_requested", license.id, { result: "send failed" });
    console.error("activation email send failed", error instanceof Error ? error.message : "unknown");
    return emailDeliveryFailure(error);
  }
  return generic;
}

export async function verifyCode(request: Request, env: Env, purpose: VerificationPurpose = "activation"): Promise<Response> {
  const cfg = settings(env);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const code = str(data.code);
  if (!EMAIL_PATTERN.test(email) || !/^\d{6}$/.test(code)) {
    return fail("invalid_input", "Enter the six-digit code from your email.");
  }
  if (!(await rateLimit(env.DB, `verify:${email}`, ...rateLimits(env).verifyCode))) {
    return fail("rate_limited", "Too many attempts. Try again later.", 429);
  }

  if (purpose === "portal") {
    const row = await env.DB.prepare(
      `SELECT * FROM portal_login_codes
        WHERE email = ? AND purpose = ? AND used_at IS NULL
        ORDER BY created_at DESC LIMIT 1`,
    )
      .bind(email, purpose)
      .first<{
        id: string;
        customer_id: string;
        code_hash: string;
        expires_at: number;
        attempt_count: number;
      }>();

    if (!row) return fail("invalid_code", "That code is not valid. Request a new one.");
    if (row.expires_at < now()) return fail("code_expired", "That code has expired. Request a new one.");
    if (row.attempt_count >= cfg.maxVerificationAttempts) {
      return fail("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429);
    }

    await env.DB.prepare("UPDATE portal_login_codes SET attempt_count = attempt_count + 1 WHERE id = ?")
      .bind(row.id)
      .run();
    const candidate = await hashCode(env.VERIFICATION_PEPPER, code);
    if (!timingSafeEqual(candidate, row.code_hash)) {
      await logEvent(env.DB, "portal_login_failed", null, {});
      return fail("invalid_code", "That code is not correct.");
    }

    await env.DB.prepare("UPDATE portal_login_codes SET used_at = ? WHERE id = ?").bind(now(), row.id).run();
    const customer = await findCustomerById(env.DB, row.customer_id);
    if (!customer) return fail("invalid_code", "That code is not valid. Request a new one.");
    const credential = await findPasswordCredential(env.DB, customer.id);
    const profile = await findPortalProfile(env.DB, customer.id);
    if (!credential || (!profile && env.PORTAL_PRODUCT !== 'economysuite')) {
      const setupToken = await issuePortalSetupToken(env, customer.id, customer.email, "migration");
      await logEvent(env.DB, "portal_migration_required", null, { password: Boolean(credential), profile: Boolean(profile) });
      return json({ authenticated: false, password_setup_required: true, setup_token: setupToken,
        email: customer.email, password_required: !credential, profile_required: !profile });
    }
    const token = generateToken();
    const csrf = generateToken();
    const expiresAt = now() + cfg.portalSessionTtlSeconds;
    await createPortalSession(env.DB, customer.id, await sha256(token), expiresAt, await sha256(csrf));
    await logEvent(env.DB, "portal_login_success", null, {});
    return jsonWithPortalSession(env, { authenticated: true, expires_at: expiresAt }, token, csrf, cfg.portalSessionTtlSeconds);
  }

  const row = await env.DB.prepare(
    `SELECT * FROM verification_codes
      WHERE email = ? AND purpose = ? AND used_at IS NULL
      ORDER BY created_at DESC LIMIT 1`,
  )
    .bind(email, purpose)
    .first<{
      id: string;
      license_id: string;
      code_hash: string;
      expires_at: number;
      attempt_count: number;
    }>();

  if (!row) {
    const emailOnly = await env.DB.prepare(
      `SELECT * FROM portal_login_codes
        WHERE email = ? AND purpose = 'activation' AND used_at IS NULL
        ORDER BY created_at DESC LIMIT 1`,
    )
      .bind(email)
      .first<{
        id: string;
        code_hash: string;
        expires_at: number;
        attempt_count: number;
      }>();

    if (!emailOnly) return fail("invalid_code", "That code is not valid. Request a new one.");
    if (emailOnly.expires_at < now()) return fail("code_expired", "That code has expired. Request a new one.");
    if (emailOnly.attempt_count >= cfg.maxVerificationAttempts) {
      return fail("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429);
    }

    await env.DB.prepare("UPDATE portal_login_codes SET attempt_count = attempt_count + 1 WHERE id = ?")
      .bind(emailOnly.id)
      .run();
    const candidate = await hashCode(env.VERIFICATION_PEPPER, code);
    if (!timingSafeEqual(candidate, emailOnly.code_hash)) {
      await logEvent(env.DB, "verification_failed", null, { result: "email only" });
      return fail("invalid_code", "That code is not correct.");
    }

    await env.DB.prepare("UPDATE portal_login_codes SET used_at = ? WHERE id = ?")
      .bind(now(), emailOnly.id)
      .run();
    const currentLicense = await findActivatableLicense(env.DB, email);
    if (!currentLicense) {
      await logEvent(env.DB, "verification_success", null, { result: "no active license" });
      return fail(
        "no_license",
        "Email verified, but no active subscription or lifetime licence was found for this account.",
        403,
      );
    }

    const grant = generateToken();
    await env.DB.prepare(
      "INSERT INTO activation_grants (id, license_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
    )
      .bind(randomId("grant"), currentLicense.id, await sha256(grant), now(), now() + 600)
      .run();
    await logEvent(env.DB, "verification_success", currentLicense.id, { result: "purchased after code request" });
    return json({ verified: true, activation_grant: grant, expires_in_seconds: 600 });
  }
  if (row.expires_at < now()) return fail("code_expired", "That code has expired. Request a new one.");
  if (row.attempt_count >= cfg.maxVerificationAttempts) {
    return fail("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429);
  }

  await env.DB.prepare("UPDATE verification_codes SET attempt_count = attempt_count + 1 WHERE id = ?")
    .bind(row.id)
    .run();

  const candidate = await hashCode(env.VERIFICATION_PEPPER, code);
  if (!timingSafeEqual(candidate, row.code_hash)) {
    await logEvent(env.DB, "verification_failed", row.license_id, {});
    return fail("invalid_code", "That code is not correct.");
  }

  await env.DB.prepare("UPDATE verification_codes SET used_at = ? WHERE id = ?").bind(now(), row.id).run();

  // Proof of email ownership, exchanged for an activation. Short-lived and
  // single-use, so it cannot be replayed to add devices later.
  const grant = generateToken();
  await env.DB.prepare(
    "INSERT INTO activation_grants (id, license_id, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
  )
    .bind(randomId("grant"), row.license_id, await sha256(grant), now(), now() + 600)
    .run();

  await logEvent(env.DB, "verification_success", row.license_id, {});
  return json({ verified: true, activation_grant: grant, expires_in_seconds: 600 });
}

async function issueAuthorization(env: Env, license: { id: string; type: LicenseType; max_devices: number }, machineId: string) {
  const cfg = settings(env);
  const issuedAt = now();
  const token = await signAuthorization(env.AUTHORIZATION_PRIVATE_KEY, {
    licenseId: license.id,
    licenseType: license.type,
    machineId,
    issuedAt,
    expiresAt: issuedAt + cfg.authorizationTtlSeconds,
    maxDevices: license.max_devices,
  });
  return { token, issuedAt, expiresAt: issuedAt + cfg.authorizationTtlSeconds };
}

async function activate(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const grant = str(data.activation_grant);
  const machineId = str(data.machine_id);
  const deviceName = str(data.device_name) || null;
  const metadata = deviceMetadata(data);

  if (!grant || !MACHINE_PATTERN.test(machineId)) {
    return fail("invalid_input", "Missing or malformed activation request.");
  }
  if (!(await rateLimit(env.DB, `act:${clientKey(request)}`, ...rateLimits(env).activate))) {
    return fail("rate_limited", "Too many activation attempts. Try again later.", 429);
  }

  const row = await env.DB.prepare(
    "SELECT id, license_id, expires_at, used_at FROM activation_grants WHERE token_hash = ?",
  )
    .bind(await sha256(grant))
    .first<{ id: string; license_id: string; expires_at: number; used_at: number | null }>();

  if (!row || row.used_at !== null || row.expires_at < now()) {
    return fail("invalid_grant", "This activation has expired. Start again from your email address.", 401);
  }

  const license = await findLicenseById(env.DB, row.license_id);
  if (!license) return fail("no_license", "No licence found.", 404);
  if (license.status !== "active") {
    return fail("license_inactive", "This licence is not currently active. Please get in touch.", 403);
  }

  const existing = await findDevice(env.DB, license.id, machineId);
  if (!existing || existing.status !== "active") {
    if ((await activeDeviceCount(env.DB, license.id)) >= license.max_devices) {
      return fail(
        "device_limit",
        `This licence is already active on ${license.max_devices} computers. Deactivate one before activating another.`,
        409,
      );
    }
  }

  await env.DB.prepare("UPDATE activation_grants SET used_at = ? WHERE id = ?").bind(now(), row.id).run();
  const device = await activateDevice(env.DB, license.id, machineId, deviceName, "email", null, metadata);
  await recordDeviceActivity(env.DB, device, "activation", clientNetwork(request), metadata);
  const authorization = await issueAuthorization(env, license, machineId);
  await logEvent(env.DB, "device_activated", license.id, { device: device.id });

  return json({
    activated: true,
    license_type: license.type,
    max_devices: license.max_devices,
    authorization: authorization.token,
    expires_at: authorization.expiresAt,
  });
}

/** Periodic re-verification: refreshes the local authorization. */
async function verify(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const licenseId = str(data.license_id);
  const machineId = str(data.machine_id);
  const metadata = deviceMetadata(data);
  if (!licenseId || !MACHINE_PATTERN.test(machineId)) {
    return fail("invalid_input", "Missing or malformed verification request.");
  }
  if (!(await rateLimit(env.DB, `ver:${licenseId}`, ...rateLimits(env).verify))) {
    return fail("rate_limited", "Too many verification attempts.", 429);
  }

  const license = await findLicenseById(env.DB, licenseId);
  if (!license) return fail("no_license", "No licence found.", 404);

  const device = await findDevice(env.DB, license.id, machineId);
  if (!device || device.status !== "active") {
    return fail("device_not_active", "This computer is not activated for that licence.", 403);
  }

  // A subscription that lapsed keeps working until the paid period plus grace
  // runs out, so a failed payment never disables software mid-competition.
  let status = license.status;
  if (license.type === "subscription" && license.current_period_end) {
    const deadline = license.current_period_end + settings(env).subscriptionGraceSeconds;
    if (status === "active" && now() > deadline) status = "expired";
  }
  if (status !== "active") {
    return fail("license_inactive", "This licence is no longer active.", 403);
  }

  await touchDevice(env.DB, device.id, metadata);
  await recordDeviceActivity(env.DB, device, "verification", clientNetwork(request), metadata);
  const authorization = await issueAuthorization(env, license, machineId);
  return json({
    valid: true,
    license_type: license.type,
    authorization: authorization.token,
    expires_at: authorization.expiresAt,
  });
}

async function activateWithKey(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const activationKey = normalizeActivationKey(str(data.activation_key));
  const machineId = str(data.machine_id);
  const deviceName = bounded(data.device_name, 120);
  const metadata = deviceMetadata(data);
  if (!activationKey || !MACHINE_PATTERN.test(machineId)) {
    return fail("invalid_input", "Enter a valid activation key and computer identifier.");
  }
  if (!(await rateLimit(env.DB, `actkey:${clientKey(request)}`, ...rateLimits(env).activationKey))) {
    return fail("rate_limited", "Too many activation attempts. Try again later.", 429);
  }
  const row = await findActivationKeyByVerifier(env.DB, await hashCode(env.VERIFICATION_PEPPER, activationKey));
  if (!row || row.status !== "active") return fail("invalid_key", "That activation key is not valid.", 401);
  const existing = await findDevice(env.DB, row.id, machineId);
  if ((!existing || existing.status !== "active") && await activeDeviceCount(env.DB, row.id) >= row.max_devices) {
    return fail("device_limit", `This licence is already active on ${row.max_devices} computers.`, 409);
  }
  const device = await activateDevice(env.DB, row.id, machineId, deviceName, "key", row.generation, metadata);
  await recordDeviceActivity(env.DB, device, "activation", clientNetwork(request), metadata);
  const authorization = await issueAuthorization(env, row, machineId);
  await logEvent(env.DB, "device_activated", row.id, { device: device.id, method: "key", generation: row.generation });
  return json({ activated: true, license_type: row.type, max_devices: row.max_devices,
    authorization: authorization.token, expires_at: authorization.expiresAt });
}

export function buildPairingPortalUrl(portalOrigin: string, token: string): string {
  const portalUrl = new URL("/approve/pairing", portalOrigin);
  portalUrl.hash = new URLSearchParams({ pair: token }).toString();
  return portalUrl.toString();
}

type PairingRow = {
  id: string;
  token_hash: string;
  machine_id: string;
  device_name: string | null;
  app_version: string | null;
  os_version: string | null;
  architecture: string | null;
  status: string;
  customer_id: string | null;
  license_id: string | null;
  created_at: number;
  expires_at: number;
  approved_at: number | null;
  used_at: number | null;
  result_code: string | null;
  result_message: string | null;
  completed_at: number | null;
  activation_started_at: number | null;
  viewed_at: number | null;
};

async function findPairingByToken(db: D1Database, token: string): Promise<PairingRow | null> {
  return db.prepare("SELECT * FROM device_pairing_sessions WHERE token_hash = ?")
    .bind(await sha256(token)).first<PairingRow>();
}

function pairingSummary(row: PairingRow) {
  return {
    id: row.id,
    device_name: row.device_name,
    app_version: row.app_version,
    os_version: row.os_version,
    architecture: row.architecture,
    status: row.status,
    created_at: row.created_at,
    expires_at: row.expires_at,
    completed_at: row.completed_at,
  };
}

async function markPairingFailed(db: D1Database, pairingId: string, code: string, message: string): Promise<void> {
  await db.prepare(`UPDATE device_pairing_sessions
    SET status = 'failed', result_code = ?, result_message = ?, completed_at = ?, activation_started_at = NULL
    WHERE id = ? AND status = 'activating'`).bind(code, message, now(), pairingId).run();
}

async function startDevicePairing(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const machineId = str(data.machine_id);
  if (!MACHINE_PATTERN.test(machineId)) return fail("invalid_input", "Missing or malformed computer identifier.");
  if (!(await rateLimit(env.DB, `pair:${clientKey(request)}`, ...rateLimits(env).activate))) {
    return fail("rate_limited", "Too many pairing attempts. Try again later.", 429);
  }
  const token = generateToken();
  const code = generateVerificationCode();
  const timestamp = now();
  const metadata = deviceMetadata(data);
  await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired' WHERE machine_id = ? AND status = 'pending'")
    .bind(machineId).run();
  await env.DB.prepare(`INSERT INTO device_pairing_sessions
      (id, token_hash, code_hash, machine_id, device_name, app_version, os_version, architecture, created_at, expires_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(randomId("pair"), await sha256(token), await hashCode(env.VERIFICATION_PEPPER, code), machineId,
      bounded(data.device_name, 120), metadata.appVersion, metadata.osVersion, metadata.architecture,
      timestamp, timestamp + 600).run();
  const portalUrl = buildPairingPortalUrl(env.PORTAL_ORIGIN, token);
  return json({ pairing_token: token, pairing_code: code, portal_url: portalUrl, expires_in_seconds: 600 });
}

async function pairingStatus(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const token = str(data.pairing_token);
  if (!token) return fail("invalid_input", "Pairing token is required.");
  if (!(await rateLimit(env.DB, `pairstatus:${clientKey(request)}`, ...rateLimits(env).pairingStatus))) {
    return fail("rate_limited", "Too many pairing checks. Try again shortly.", 429);
  }
  const row = await findPairingByToken(env.DB, token);
  if (!row) return fail("pairing_expired", "This pairing request has expired.", 410);
  const timestamp = now();
  if (row.status === "pending" && row.expires_at < timestamp) {
    await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired', completed_at = ? WHERE id = ? AND status = 'pending'")
      .bind(timestamp, row.id).run();
    return fail("pairing_expired", "This pairing request has expired.", 410);
  }
  if (row.status === "expired") return fail("pairing_expired", "This pairing request has expired.", 410);
  if (row.status === "declined") return fail("pairing_declined", row.result_message ?? "This pairing request was declined.", 409);
  if (row.status === "failed") return fail(row.result_code ?? "pairing_failed", row.result_message ?? "Activation could not be completed.", 409);
  if (row.status === "pending") return json({ status: "pending", portal_viewed: Boolean(row.viewed_at) }, 202);
  if (row.status === "used") return fail("pairing_used", "This pairing request has already been used.", 409);
  if (row.status === "activating") {
    if (row.activation_started_at && timestamp - row.activation_started_at > 60) {
      await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'approved', activation_started_at = NULL WHERE id = ? AND status = 'activating'")
        .bind(row.id).run();
    }
    return json({ status: "pending", portal_viewed: Boolean(row.viewed_at) }, 202);
  }
  if (row.status !== "approved" || !row.license_id) return fail("pairing_invalid", "This pairing request is not available.", 409);

  const claimed = await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'activating', activation_started_at = ? WHERE id = ? AND status = 'approved'")
    .bind(timestamp, row.id).run();
  if (!claimed.meta.changes) return json({ status: "pending" }, 202);

  const license = await findLicenseById(env.DB, row.license_id);
  if (!license || license.status !== "active") {
    await markPairingFailed(env.DB, row.id, "license_inactive", "The selected licence is no longer active.");
    return fail("license_inactive", "The selected licence is no longer active.", 403);
  }
  const machineId = row.machine_id;
  const existing = await findDevice(env.DB, license.id, machineId);
  if ((!existing || existing.status !== "active") && await activeDeviceCount(env.DB, license.id) >= license.max_devices) {
    await markPairingFailed(env.DB, row.id, "device_limit", "The selected licence has no available computer slots.");
    return fail("device_limit", "The selected licence has no available computer slots.", 409);
  }
  try {
    const metadata = { appVersion: row.app_version, osVersion: row.os_version, architecture: row.architecture };
    const device = await activateDevice(env.DB, license.id, machineId, row.device_name, "email", null, metadata);
    await recordDeviceActivity(env.DB, device, "activation", clientNetwork(request), metadata);
    const authorization = await issueAuthorization(env, license, machineId);
    await env.DB.prepare(`UPDATE device_pairing_sessions
      SET status = 'used', used_at = ?, completed_at = ?, result_code = 'activated', result_message = NULL, activation_started_at = NULL
      WHERE id = ? AND status = 'activating'`).bind(timestamp, now(), row.id).run();
    await logEvent(env.DB, "device_activated", license.id, { device: device.id, method: "portal_pairing" });
    return json({ status: "activated", activated: true, license_type: license.type, max_devices: license.max_devices,
      authorization: authorization.token, expires_at: authorization.expiresAt });
  } catch (error) {
    console.error("pairing activation failed", error instanceof Error ? error.message : "unknown");
    await markPairingFailed(env.DB, row.id, "activation_failed", "Activation could not be completed. Please try again from the computer.");
    return fail("activation_failed", "Activation could not be completed. Please try again from the computer.", 500);
  }
}

async function portalPairingInspect(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to pair a computer.", 401);
  const setupError = portalSetupGate(auth, "pairing a computer");
  if (setupError) return setupError;
  const data = await readJson(request);
  const token = str(data.pairing_token);
  const code = str(data.pairing_code).replace(/\D/g, "").slice(0, 6);
  if (!token && code.length !== 6) return fail("invalid_input", "Enter the six-digit code or scan the QR code.");
  const field = token ? "token_hash" : "code_hash";
  const value = token ? await sha256(token) : await hashCode(env.VERIFICATION_PEPPER, code);
  const row = await env.DB.prepare(`SELECT id, machine_id, device_name, app_version, os_version, architecture, status, expires_at
      FROM device_pairing_sessions WHERE ${field} = ? AND status = 'pending' ORDER BY created_at DESC LIMIT 1`)
    .bind(value).first<Record<string, string | number | null>>();
  if (!row || Number(row.expires_at) < now()) return fail("pairing_expired", "This pairing request is invalid or expired.", 410);
  return json({ pairing: row });
}

async function portalPairingConfirm(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to pair a computer.", 401);
  const setupError = portalSetupGate(auth, "pairing a computer");
  if (setupError) return setupError;
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const pairingId = str(data.pairing_id);
  const licenseId = str(data.license_id);
  if (!/^pair_[A-Za-z0-9]{16,80}$/.test(pairingId) || !licenseId) return fail("invalid_input", "Choose a licence for this computer.");
  const license = await findLicenseById(env.DB, licenseId);
  if (!license || license.customer_id !== auth.customer.id || license.status !== "active") return fail("not_found", "Active licence not found.", 404);
  const pair = await env.DB.prepare("SELECT machine_id, status, expires_at FROM device_pairing_sessions WHERE id = ?")
    .bind(pairingId).first<{ machine_id: string; status: string; expires_at: number }>();
  if (!pair || pair.status !== "pending" || pair.expires_at < now()) return fail("pairing_expired", "This pairing request is no longer available.", 410);
  const existing = await findDevice(env.DB, license.id, pair.machine_id);
  if ((!existing || existing.status !== "active") && await activeDeviceCount(env.DB, license.id) >= license.max_devices) {
    return fail("device_limit", "This licence has no available computer slots.", 409);
  }
  const approved = await env.DB.prepare(`UPDATE device_pairing_sessions SET status = 'approved', customer_id = ?, license_id = ?, approved_at = ?
      WHERE id = ? AND status = 'pending'`).bind(auth.customer.id, license.id, now(), pairingId).run();
  if (!approved.meta.changes) return fail("pairing_busy", "This pairing request was already approved. Refresh the page.", 409);
  await logEvent(env.DB, "device_pairing_approved", license.id, { pairing: pairingId });
  return json({ approved: true });
}

function pairingTokenInput(data: Record<string, unknown>): string | null {
  const token = str(data.pairing_token);
  return /^[A-Za-z0-9_-]{20,256}$/.test(token) ? token : null;
}

async function portalPairingView(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to approve this computer.", 401);
  const setupError = portalSetupGate(auth, "approving a computer");
  if (setupError) return setupError;
  const data = await readJson(request);
  const token = pairingTokenInput(data);
  if (!token) return fail("invalid_input", "This pairing link is not valid.");
  const row = await findPairingByToken(env.DB, token);
  if (!row || (row.customer_id && row.customer_id !== auth.customer.id)) {
    return fail("not_found", "This pairing request is not available.", 404);
  }
  if (row.status === "pending" && row.expires_at < now()) {
    await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired', completed_at = ? WHERE id = ? AND status = 'pending'")
      .bind(now(), row.id).run();
    row.status = "expired";
    row.completed_at = now();
  }
  await env.DB.prepare("UPDATE device_pairing_sessions SET viewed_at = COALESCE(viewed_at, ?) WHERE id = ?")
    .bind(now(), row.id).run();
  row.viewed_at = row.viewed_at ?? now();
  const licenses = await listLicensesForCustomer(env.DB, auth.customer.id);
  const licenseOptions = await Promise.all(licenses.map(async (license) => {
    const activeDevices = await activeDeviceCount(env.DB, license.id);
    const existing = await findDevice(env.DB, license.id, row.machine_id);
    const availableSlots = Math.max(0, license.max_devices - activeDevices);
    const canApprove = license.status === "active" && (availableSlots > 0 || existing?.status === "active");
    return {
      id: license.id,
      type: license.type,
      status: license.status,
      max_devices: license.max_devices,
      active_devices: activeDevices,
      available_slots: availableSlots,
      can_approve: canApprove,
    };
  }));
  return json({ pairing: pairingSummary(row), licenses: licenseOptions });
}

async function portalPairingApprove(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to approve this computer.", 401);
  const setupError = portalSetupGate(auth, "approving a computer");
  if (setupError) return setupError;
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const token = pairingTokenInput(data);
  const licenseId = str(data.license_id);
  if (!token || !licenseId) return fail("invalid_input", "Choose a licence for this computer.");
  const row = await findPairingByToken(env.DB, token);
  if (!row || (row.customer_id && row.customer_id !== auth.customer.id)) return fail("not_found", "This pairing request is not available.", 404);
  if (row.status === "pending" && row.expires_at < now()) {
    await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired', completed_at = ? WHERE id = ? AND status = 'pending'")
      .bind(now(), row.id).run();
    return fail("pairing_expired", "This pairing request has expired.", 410);
  }
  const license = await findLicenseById(env.DB, licenseId);
  if (!license || license.customer_id !== auth.customer.id || license.status !== "active") {
    return fail("not_found", "Active licence not found.", 404);
  }
  const existing = await findDevice(env.DB, license.id, row.machine_id);
  if ((!existing || existing.status !== "active") && await activeDeviceCount(env.DB, license.id) >= license.max_devices) {
    return fail("device_limit", "The selected licence has no available computer slots.", 409);
  }
  const approved = await env.DB.prepare(`UPDATE device_pairing_sessions
    SET status = 'approved', customer_id = ?, license_id = ?, approved_at = ?, result_code = NULL, result_message = NULL, completed_at = NULL
    WHERE id = ? AND status = 'pending'`).bind(auth.customer.id, license.id, now(), row.id).run();
  if (!approved.meta.changes) return fail("pairing_busy", "This pairing request is no longer available.", 409);
  await logEvent(env.DB, "device_pairing_approved", license.id, { pairing: row.id, source: "qr" });
  return json({ approved: true, status: "approved" });
}

async function portalPairingDecline(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to manage this pairing request.", 401);
  const setupError = portalSetupGate(auth, "managing this pairing request");
  if (setupError) return setupError;
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const token = pairingTokenInput(data);
  if (!token) return fail("invalid_input", "This pairing link is not valid.");
  const row = await findPairingByToken(env.DB, token);
  if (!row || (row.customer_id && row.customer_id !== auth.customer.id)) return fail("not_found", "This pairing request is not available.", 404);
  if (row.status === "pending" && row.expires_at < now()) {
    await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired', completed_at = ? WHERE id = ? AND status = 'pending'")
      .bind(now(), row.id).run();
    return fail("pairing_expired", "This pairing request has expired.", 410);
  }
  if (row.status === "declined") return json({ declined: true, status: "declined" });
  const declined = await env.DB.prepare(`UPDATE device_pairing_sessions
    SET status = 'declined', customer_id = ?, result_code = 'declined', result_message = 'This pairing request was declined.', completed_at = ?
    WHERE id = ? AND status = 'pending'`).bind(auth.customer.id, now(), row.id).run();
  if (!declined.meta.changes) return fail("pairing_busy", "This pairing request is no longer available.", 409);
  await logEvent(env.DB, "device_pairing_declined", row.license_id, { pairing: row.id, source: "qr" });
  return json({ declined: true, status: "declined" });
}

async function portalPairingResult(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to view this pairing request.", 401);
  const setupError = portalSetupGate(auth, "viewing this pairing request");
  if (setupError) return setupError;
  const data = await readJson(request);
  const token = pairingTokenInput(data);
  if (!token) return fail("invalid_input", "This pairing link is not valid.");
  const row = await findPairingByToken(env.DB, token);
  if (!row || (row.customer_id && row.customer_id !== auth.customer.id)) return fail("not_found", "This pairing request is not available.", 404);
  if (row.status === "pending" && row.expires_at < now()) {
    await env.DB.prepare("UPDATE device_pairing_sessions SET status = 'expired', completed_at = ? WHERE id = ? AND status = 'pending'")
      .bind(now(), row.id).run();
    return json({ status: "expired", message: "This pairing request has expired." });
  }
  const status = row.status === "used" ? "activated" : row.status;
  return json({ status, message: row.result_message ?? (status === "activating" ? "Waiting for the computer to finish activation." : null), completed_at: row.completed_at });
}

async function deactivate(request: Request, env: Env): Promise<Response> {
  const data = await readJson(request);
  const grant = str(data.activation_grant);
  const machineId = str(data.machine_id);
  if (!grant || !MACHINE_PATTERN.test(machineId)) {
    return fail("invalid_input", "Missing or malformed request.");
  }

  // Deactivation frees a paid seat, so it needs the same proof of email
  // ownership that activation does.
  const row = await env.DB.prepare(
    "SELECT id, license_id, expires_at, used_at FROM activation_grants WHERE token_hash = ?",
  )
    .bind(await sha256(grant))
    .first<{ id: string; license_id: string; expires_at: number; used_at: number | null }>();
  if (!row || row.used_at !== null || row.expires_at < now()) {
    return fail("invalid_grant", "This request has expired. Start again from your email address.", 401);
  }

  await env.DB.prepare("UPDATE activation_grants SET used_at = ? WHERE id = ?").bind(now(), row.id).run();
  const removed = await deactivateDevice(env.DB, row.license_id, machineId);
  if (removed) await logEvent(env.DB, "device_deactivated", row.license_id, {});
  return json({ deactivated: removed });
}

/* ------------------------------------------------------- Customer portal */

async function authenticatedPortal(request: Request, env: Env) {
  const token = portalToken(request, env);
  if (!token) return null;
  const session = await findPortalSession(env.DB, await sha256(token));
  if (!session) return null;
  if (session.expires_at < now()) {
    await revokePortalSession(env.DB, session.token_hash);
    return null;
  }
  const customer = await findCustomerById(env.DB, session.customer_id);
  if (!customer) return null;
  if (env.PORTAL_PRODUCT !== 'economysuite' || now() - session.last_seen_at >= 300)
    await touchPortalSession(env.DB, session.id);
  const credential = await findPasswordCredential(env.DB, customer.id);
  const profile = await findPortalProfile(env.DB, customer.id);
  return { token, session, customer, credential, profile, requiresSetup: !credential || (env.PORTAL_PRODUCT !== 'economysuite' && !profile) };
}

function portalSetupGate(auth: Awaited<ReturnType<typeof authenticatedPortal>>, action: string): Response | null {
  return auth?.requiresSetup ? fail("password_setup_required", `Complete your account setup before ${action}.`, 428) : null;
}

function passwordFrom(data: Record<string, unknown>, key: string): string {
  return typeof data[key] === "string" ? data[key] as string : "";
}

function validPassword(password: string): boolean {
  const length = Array.from(password).length;
  return length >= PASSWORD_MIN_LENGTH && length <= PASSWORD_MAX_LENGTH
    && /\p{L}/u.test(password)
    && /\p{N}/u.test(password)
    && /[\p{P}\p{S}]/u.test(password);
}

function acceptablePasswordInput(password: string): boolean {
  const length = Array.from(password).length;
  return length > 0 && length <= PASSWORD_MAX_LENGTH;
}

function passwordInputError(): Response {
  return fail("invalid_password", `Use ${PASSWORD_MIN_LENGTH}-${PASSWORD_MAX_LENGTH} characters, including a letter, number, and symbol.`);
}

function profileValues(data: Record<string, unknown>): { firstName: string; lastName: string; clubName: string | null } | null {
  const firstName = str(data.first_name);
  const lastName = str(data.last_name);
  const clubName = bounded(data.club_name, 160);
  if (!firstName || !lastName || Array.from(firstName).length > 80 || Array.from(lastName).length > 80) return null;
  return { firstName, lastName, clubName };
}

function profileInputError(): Response {
  return fail("invalid_profile", "Enter your first name and surname. Club name is optional.");
}

async function newPortalSession(env: Env, customerId: string): Promise<{ token: string; csrf: string; expiresAt: number }> {
  const cfg = settings(env);
  const token = generateToken();
  const csrf = generateToken();
  const expiresAt = now() + cfg.portalSessionTtlSeconds;
  await createPortalSession(env.DB, customerId, await sha256(token), expiresAt, await sha256(csrf));
  return { token, csrf, expiresAt };
}

function registrationGeneric(env: Env): Response {
  return json({ sent: true, expires_in_minutes: Math.floor(settings(env).verificationCodeTtlSeconds / 60) });
}

async function portalRegistrationRequestCode(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  if (!EMAIL_PATTERN.test(email) || email.length > 254) return fail("invalid_email", "Enter a valid email address.");
  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `registration-email:${await sha256(email)}`, ...limits.registrationRequest))
      || !(await rateLimit(env.DB, `registration-ip:${clientKey(request)}`, ...limits.registrationRequest))) {
    return fail("rate_limited", "Too many registration requests. Try again later.", 429);
  }

  const customer = await findCustomerByEmail(env.DB, email);
  const credential = customer ? await findPasswordCredential(env.DB, customer.id) : null;
  const profile = customer ? await findPortalProfile(env.DB, customer.id) : null;
  // A complete account is never given a registration code. The generic
  // response keeps the endpoint from becoming an account-enumeration oracle.
  if (credential && (profile || env.PORTAL_PRODUCT === 'economysuite')) return registrationGeneric(env);

  await invalidatePortalRegistrationChallenges(env.DB, email, "registration");
  const code = generateVerificationCode();
  await createPortalRegistrationChallenge(
    env.DB, customer?.id ?? null, email,
    await hashCode(env.VERIFICATION_PEPPER, code), "registration",
    now() + settings(env).verificationCodeTtlSeconds,
  );
  try {
    await sendVerificationCode(env, email, code, Math.floor(settings(env).verificationCodeTtlSeconds / 60), "registration");
    await logEvent(env.DB, "portal_registration_requested", null, { result: "sent" });
  } catch (error) {
    await logEvent(env.DB, "portal_registration_requested", null, { result: "send_failed" });
    console.error("portal registration email send failed", error instanceof Error ? error.message : "unknown");
    return emailDeliveryFailure(error);
  }
  return registrationGeneric(env);
}

async function issuePortalSetupToken(env: Env, customerId: string, email: string, purpose: "migration" | "registration"): Promise<string> {
  await invalidatePortalRegistrationChallenges(env.DB, email, purpose);
  const challenge = await createPortalRegistrationChallenge(
    env.DB, customerId, email, await hashCode(env.VERIFICATION_PEPPER, generateToken()), purpose,
    now() + SETUP_TOKEN_TTL_SECONDS,
  );
  const setupToken = generateToken();
  if (!(await markPortalRegistrationVerified(env.DB, challenge.id, await sha256(setupToken)))) {
    throw new Error("portal setup challenge could not be verified");
  }
  return setupToken;
}

async function portalRegistrationVerifyCode(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const code = str(data.code);
  if (!EMAIL_PATTERN.test(email) || !/^\d{6}$/.test(code)) return fail("invalid_input", "Enter the six-digit code from your email.");
  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `registration-verify-email:${await sha256(email)}`, ...limits.registrationVerify))
      || !(await rateLimit(env.DB, `registration-verify-ip:${clientKey(request)}`, ...limits.registrationVerify))) {
    return fail("rate_limited", "Too many attempts. Try again later.", 429);
  }
  const challenge = await findLatestPortalRegistrationChallenge(env.DB, email, "registration");
  if (!challenge) return fail("invalid_code", "That code is not valid. Request a new one.");
  if (challenge.expires_at < now()) return fail("code_expired", "That code has expired. Request a new one.", 410);
  if (challenge.attempt_count >= settings(env).maxVerificationAttempts) return fail("too_many_attempts", "Too many incorrect attempts. Request a new code.", 429);
  await incrementPortalRegistrationAttempts(env.DB, challenge.id);
  if (!timingSafeEqual(await hashCode(env.VERIFICATION_PEPPER, code), challenge.code_hash)) {
    return fail("invalid_code", "That code is not correct.");
  }
  const setupToken = generateToken();
  if (!(await markPortalRegistrationVerified(env.DB, challenge.id, await sha256(setupToken)))) {
    return fail("invalid_code", "That code is no longer valid. Request a new one.");
  }
  const customer = challenge.customer_id ? await findCustomerById(env.DB, challenge.customer_id) : null;
  const credential = customer ? await findPasswordCredential(env.DB, customer.id) : null;
  const profile = customer ? await findPortalProfile(env.DB, customer.id) : null;
  if (credential && (profile || env.PORTAL_PRODUCT === 'economysuite')) return fail("account_exists", "This email is already registered. Sign in instead.", 409);
  return json({ verified: true, setup_token: setupToken, email, password_required: !credential, profile_required: !profile });
}

async function portalRegistrationComplete(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const setupToken = str(data.setup_token);
  if (!EMAIL_PATTERN.test(email)) return fail("invalid_input", "Your registration session is incomplete. Start again.");
  const profile = profileValues(data);
  const playerRegistration = env.PORTAL_PRODUCT === 'economysuite';
  if (!profile && !playerRegistration) return profileInputError();
  const password = passwordFrom(data, "password");
  const confirmation = passwordFrom(data, "password_confirmation");
  const tokenHash = setupToken ? await sha256(setupToken) : null;
  const challenge = tokenHash ? await findPortalRegistrationChallengeBySetupToken(env.DB, tokenHash) : null;
  const sessionAuth = !challenge ? await authenticatedPortal(request, env) : null;
  if (!challenge && (!sessionAuth || !sessionAuth.requiresSetup || !sessionAuth.credential || sessionAuth.profile || sessionAuth.customer.email !== email
      || !(await portalPasswordMutationAllowed(request, env, sessionAuth.session.token_hash, sessionAuth.session.csrf_token_hash ?? null)))) {
    return fail("setup_expired", "Your registration session has expired. Start again.", 410);
  }
  if (challenge && (challenge.email !== email || challenge.expires_at < now())) return fail("setup_expired", "Your registration session has expired. Start again.", 410);
  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `registration-complete:${tokenHash || sessionAuth?.customer.id}`, ...limits.registrationComplete))
      || !(await rateLimit(env.DB, `registration-complete-ip:${clientKey(request)}`, ...limits.registrationComplete))) {
    return fail("rate_limited", "Too many attempts. Try again later.", 429);
  }

  const existing = await findCustomerByEmail(env.DB, email);
  if (challenge?.customer_id && (!existing || existing.id !== challenge.customer_id)) return fail("invalid_input", "Your registration session is no longer valid. Start again.");
  const customer = sessionAuth?.customer ?? existing ?? await upsertCustomer(env.DB, email, null);
  const credential = await findPasswordCredential(env.DB, customer.id);
  if (!credential) {
    if (!validPassword(password) || password !== confirmation) {
      return password === confirmation ? passwordInputError() : fail("password_mismatch", "The passwords do not match.");
    }
    try {
      await createPasswordCredential(env.DB, customer.id, await hashPassword(password));
    } catch {
      if (!(await findPasswordCredential(env.DB, customer.id))) throw new Error("password creation failed");
    }
  }
  if (profile && !playerRegistration) await savePortalProfile(env.DB, customer.id, profile.firstName, profile.lastName, profile.clubName);
  if (challenge && !(await completePortalRegistrationChallenge(env.DB, challenge.id))) return fail("setup_expired", "Your registration session is no longer valid. Start again.", 410);
  if (sessionAuth) await revokePortalSession(env.DB, sessionAuth.session.token_hash);
  await logEvent(env.DB, "portal_registration_completed", null, { result: existing ? "profile_completed" : "registered" });
  return json({ registered: true });
}

async function portalProfileUpdate(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in before updating your profile.", 401);
  if (!(await portalPasswordMutationAllowed(request, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null))) return fail("forbidden", "This request is not allowed.", 403);
  const profile = profileValues(await readJson(request));
  if (!profile) return profileInputError();
  await savePortalProfile(env.DB, auth.customer.id, profile.firstName, profile.lastName, profile.clubName);
  return json({ profile: { first_name: profile.firstName, last_name: profile.lastName, club_name: profile.clubName } });
}

async function portalPasswordLogin(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const password = passwordFrom(data, "password");
  if (!EMAIL_PATTERN.test(email)) return fail("invalid_email", "Enter a valid email address.");
  // Existing accounts may have been created before the strong-password policy.
  // They can still sign in and are encouraged to change the password later.
  if (!acceptablePasswordInput(password)) return fail("invalid_password", "Enter your password.");

  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `password-login-email:${await sha256(email)}`, ...limits.passwordLogin))
      || !(await rateLimit(env.DB, `password-login-ip:${clientKey(request)}`, ...limits.passwordLogin))) {
    return fail("rate_limited", "Too many sign-in attempts. Try again later or use email code sign-in.", 429);
  }

  const customer = await findCustomerByEmail(env.DB, email);
  const credential = customer ? await findPasswordCredential(env.DB, customer.id) : null;
  if (!customer || !credential) {
    await verifyPasswordAgainstDummy(password);
    await logEvent(env.DB, "portal_password_login_failed", null, { reason: "invalid_credentials" });
    return fail("invalid_credentials", "Email or password is incorrect.", 401);
  }
  if (!(await verifyPassword(password, credential.password_hash))) {
    await logEvent(env.DB, "portal_password_login_failed", null, { reason: "invalid_credentials" });
    return fail("invalid_credentials", "Email or password is incorrect.", 401);
  }
  const session = await newPortalSession(env, customer.id);
  await logEvent(env.DB, "portal_password_login_success", null, {});
  return jsonWithPortalSession(env,
    { authenticated: true, expires_at: session.expiresAt, password_setup_required: env.PORTAL_PRODUCT === 'economysuite' ? !credential : !credential || !(await findPortalProfile(env.DB, customer.id)) },
    session.token,
    session.csrf,
    settings(env).portalSessionTtlSeconds,
  );
}

async function portalPasswordEnroll(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in before creating a password.", 401);
  if (!(await portalPasswordMutationAllowed(request, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null))) {
    return fail("forbidden", "This request is not allowed.", 403);
  }
  const password = passwordFrom(await readJson(request), "password");
  if (!validPassword(password)) return passwordInputError();
  if (await findPasswordCredential(env.DB, auth.customer.id)) {
    return fail("password_exists", "A password is already set. Change it instead.", 409);
  }
  await createPasswordCredential(env.DB, auth.customer.id, await hashPassword(password));
  await logEvent(env.DB, "portal_password_created", null, {});
  return json({ password_configured: true });
}

async function portalPasswordChange(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in before changing your password.", 401);
  if (!(await portalPasswordMutationAllowed(request, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null))) {
    return fail("forbidden", "This request is not allowed.", 403);
  }
  const data = await readJson(request);
  const currentPassword = passwordFrom(data, "current_password");
  const newPassword = passwordFrom(data, "new_password");
  if (!acceptablePasswordInput(currentPassword) || !validPassword(newPassword)) return passwordInputError();
  const credential = await findPasswordCredential(env.DB, auth.customer.id);
  if (!credential || !(await verifyPassword(currentPassword, credential.password_hash))) {
    return fail("invalid_credentials", "The current password is incorrect.", 401);
  }
  await updatePasswordCredential(env.DB, auth.customer.id, await hashPassword(newPassword));
  await revokePortalSessionsForCustomer(env.DB, auth.customer.id);
  const session = await newPortalSession(env, auth.customer.id);
  await logEvent(env.DB, "portal_password_changed", null, {});
  return jsonWithPortalSession(env,
    { password_configured: true, expires_at: session.expiresAt },
    session.token,
    session.csrf,
    settings(env).portalSessionTtlSeconds,
  );
}

async function portalPasswordResetRequest(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const cfg = settings(env);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  if (!EMAIL_PATTERN.test(email)) return fail("invalid_email", "Enter a valid email address.");
  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `password-reset-email:${await sha256(email)}`, ...limits.passwordResetRequest))
      || !(await rateLimit(env.DB, `password-reset-ip:${clientKey(request)}`, ...limits.passwordResetRequest))) {
    return fail("rate_limited", "Too many reset requests. Try again later.", 429);
  }
  const customer = await findCustomerByEmail(env.DB, email);
  const credential = customer ? await findPasswordCredential(env.DB, customer.id) : null;
  if (customer && credential) {
    await invalidatePasswordResetCodes(env.DB, customer.id);
    const code = generateVerificationCode();
    await createPasswordResetCode(env.DB, customer.id, email, await hashCode(env.VERIFICATION_PEPPER, code), now() + cfg.verificationCodeTtlSeconds);
    try {
      await sendVerificationCode(env, email, code, Math.floor(cfg.verificationCodeTtlSeconds / 60), "password_reset");
      await logEvent(env.DB, "portal_password_reset_requested", null, { result: "sent" });
    } catch {
      await logEvent(env.DB, "portal_password_reset_requested", null, { result: "send_failed" });
    }
  } else {
    await logEvent(env.DB, "portal_password_reset_requested", null, { result: "generic" });
  }
  return json({ sent: true, expires_in_minutes: Math.floor(cfg.verificationCodeTtlSeconds / 60) });
}

async function portalPasswordReset(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const cfg = settings(env);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const code = str(data.code);
  const newPassword = passwordFrom(data, "new_password");
  if (!EMAIL_PATTERN.test(email) || !/^\d{6}$/.test(code)) return fail("invalid_code", "That code is not valid. Request a new one.");
  if (!validPassword(newPassword)) return passwordInputError();
  const limits = rateLimits(env);
  if (!(await rateLimit(env.DB, `password-reset-verify-email:${await sha256(email)}`, ...limits.passwordResetVerify))
      || !(await rateLimit(env.DB, `password-reset-verify-ip:${clientKey(request)}`, ...limits.passwordResetVerify))) {
    return fail("rate_limited", "Too many reset attempts. Try again later.", 429);
  }
  const row = await findLatestPasswordResetCode(env.DB, email);
  if (!row || row.expires_at < now() || row.attempt_count >= cfg.maxVerificationAttempts) {
    return fail("invalid_code", "That code is not valid. Request a new one.");
  }
  await incrementPasswordResetAttempts(env.DB, row.id);
  const candidate = await hashCode(env.VERIFICATION_PEPPER, code);
  if (!timingSafeEqual(candidate, row.code_hash)) return fail("invalid_code", "That code is not correct.");
  const customer = await findCustomerById(env.DB, row.customer_id);
  if (!customer) return fail("invalid_code", "That code is not valid. Request a new one.");
  if (!(await consumePasswordResetCode(env.DB, row.id))) return fail("invalid_code", "That code is no longer valid. Request a new one.");
  await updatePasswordCredential(env.DB, customer.id, await hashPassword(newPassword));
  await invalidatePasswordResetCodes(env.DB, customer.id);
  await revokePortalSessionsForCustomer(env.DB, customer.id);
  const session = await newPortalSession(env, customer.id);
  await logEvent(env.DB, "portal_password_reset_completed", null, {});
  return jsonWithPortalSession(env,
    { authenticated: true, password_configured: true, expires_at: session.expiresAt },
    session.token,
    session.csrf,
    settings(env).portalSessionTtlSeconds,
  );
}

function publicLicense(license: Awaited<ReturnType<typeof findLicenseById>>) {
  if (!license) return null;
  return {
    id: license.id,
    type: license.type,
    status: license.status,
    max_devices: license.max_devices,
    stripe_subscription_id: license.stripe_subscription_id,
    current_period_end: license.current_period_end,
    created_at: license.created_at,
    updated_at: license.updated_at,
    last_stripe_sync: license.last_stripe_sync,
  };
}

async function portalAccount(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to view your customer account.", 401);
  if (env.PORTAL_PRODUCT === 'economysuite') return json({ customer: { email: auth.customer.email }, password_setup_required: !auth.credential });
  if (auth.requiresSetup) {
    return json({
      customer: { email: auth.customer.email },
      profile: auth.profile ? { first_name: auth.profile.first_name, last_name: auth.profile.last_name, club_name: auth.profile.club_name } : null,
      password_configured: Boolean(auth.credential), profile_complete: Boolean(auth.profile), password_setup_required: true,
      session_expires_at: auth.session.expires_at,
    });
  }

  const licenses = await listLicensesForCustomer(env.DB, auth.customer.id);
  const devices = await listDevicesForCustomer(env.DB, auth.customer.id);
  const orders = await listLjrOrdersForCustomer(env.DB, auth.customer.id);
  let invoices: Record<string, unknown>[] = [];
  if (env.STRIPE_SECRET_KEY && auth.customer.stripe_customer_id) {
    try {
      const rows = await stripeApi(env.STRIPE_SECRET_KEY).getInvoices(auth.customer.stripe_customer_id);
      invoices = rows.map((invoice) => ({
        id: invoice.id,
        status: invoice.status,
        amount_paid: invoice.amount_paid,
        currency: invoice.currency,
        created: invoice.created,
        hosted_invoice_url: invoice.hosted_invoice_url ?? null,
        invoice_pdf: invoice.invoice_pdf ?? null,
      }));
    } catch {
      // The account view remains useful if Stripe is temporarily unavailable.
    }
  }

  const deviceCounts = await Promise.all(
    licenses.map(async (license) => [license.id, await activeDeviceCount(env.DB, license.id)] as const),
  );
  const keyStates = await Promise.all(licenses.map(async (license) => {
    const key = await findActivationKeyByLicense(env.DB, license.id);
    return [license.id, key ? { exists: true, generation: key.generation, created_at: key.created_at,
      rotated_at: key.rotated_at } : { exists: false }] as const;
  }));
  const counts = new Map(deviceCounts);
  const keys = Object.fromEntries(keyStates);
  return json({
    customer: { email: auth.customer.email },
    profile: auth.profile ? { first_name: auth.profile.first_name, last_name: auth.profile.last_name, club_name: auth.profile.club_name } : null,
    password_configured: Boolean(auth.credential),
    profile_complete: Boolean(auth.profile),
    password_setup_required: auth.requiresSetup,
    licenses: licenses.map((license) => ({ ...publicLicense(license), active_devices: counts.get(license.id) ?? 0 })),
    devices: devices.map((device) => ({
      id: device.id,
      license_id: device.license_id,
      machine_id: device.machine_id,
      device_name: device.device_name,
      activated_at: device.activated_at,
      last_verified_at: device.last_verified_at,
      deactivated_at: device.deactivated_at,
      status: device.status,
      activation_method: device.activation_method,
      activation_key_generation: device.activation_key_generation,
      app_version: device.app_version,
      os_version: device.os_version,
      architecture: device.architecture,
    })),
    activation_keys: keys,
    invoices,
    orders: orders.map(publicLjrOrder),
    additional_computers: eligibleAdditionalComputerOffers(licenses),
    billing: {
      customer_portal_available: Boolean(env.STRIPE_SECRET_KEY && auth.customer.stripe_customer_id),
    },
    session_expires_at: auth.session.expires_at,
  });
}

async function portalAdditionalComputers(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to purchase additional computers.", 401);
  const setupError = portalSetupGate(auth, "purchasing additional computers");
  if (setupError) return setupError;
  const origin = request.headers.get("Origin");
  if (origin && origin !== env.PORTAL_ORIGIN) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const licenseId = str(data.license_id);
  const quantity = typeof data.quantity === "number" ? data.quantity : Number(data.quantity);
  if (!licenseId || !Number.isInteger(quantity)) return fail("invalid_input", "Choose a whole number of computers.");
  const license = await findLicenseById(env.DB, licenseId);
  if (!license || license.customer_id !== auth.customer.id) return fail("not_found", "Licence not found.", 404);
  if (license.status !== "active" || license.type !== "lifetime") return fail("not_eligible", "Additional computers are available only for an active lifetime licence.", 403);
  const remaining = LIFETIME_MAX_DEVICES - license.max_devices;
  if (remaining < 1) return fail("at_limit", "This licence already has the maximum number of computers.", 409);
  if (quantity < 1 || quantity > remaining) return fail("invalid_quantity", "That quantity is not available for this licence.", 400);
  if (!env.STRIPE_SECRET_KEY || !auth.customer.stripe_customer_id) return fail("billing_unavailable", "Billing is not available for this account yet.", 503);
  const prices = additionalComputerPrices(quantity, license.max_devices);
  const url = await stripeApi(env.STRIPE_SECRET_KEY).createAdditionalComputerCheckout({
    customerId: auth.customer.stripe_customer_id, licenseId, quantity, pricesCzk: prices,
    successUrl: new URL("/dashboard?additional_computers=success", env.PORTAL_ORIGIN).toString(),
    cancelUrl: new URL("/dashboard?additional_computers=cancelled", env.PORTAL_ORIGIN).toString(),
  });
  await logEvent(env.DB, "additional_computers_checkout_created", license.id, { quantity, amount: prices.reduce((a, b) => a + b, 0) * 100, currency: "czk" });
  return json({ url, quantity, amount: prices.reduce((a, b) => a + b, 0) * 100, currency: "czk" });
}
async function portalBilling(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to manage billing.", 401);
  const setupError = portalSetupGate(auth, "managing billing");
  if (setupError) return setupError;
  if (!env.STRIPE_SECRET_KEY || !auth.customer.stripe_customer_id) {
    return fail("billing_unavailable", "Billing management is not available for this account yet.", 503);
  }
  const url = await stripeApi(env.STRIPE_SECRET_KEY).createBillingPortalSession(
    auth.customer.stripe_customer_id,
    new URL("/dashboard", env.PORTAL_ORIGIN).toString(),
  );
  await logEvent(env.DB, "billing_portal_opened", null, { customer: auth.customer.id });
  return json({ url });
}

async function portalDeactivateDevice(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to manage devices.", 401);
  const setupError = portalSetupGate(auth, "managing devices");
  if (setupError) return setupError;
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const deviceId = str(data.device_id);
  if (!/^dev_[A-Za-z0-9]{16,80}$/.test(deviceId)) return fail("invalid_input", "Missing or malformed device.");
  const result = await deactivateDeviceForCustomer(env.DB, auth.customer.id, deviceId);
  if (result.removed && result.licenseId) {
    await logEvent(env.DB, "device_deactivated", result.licenseId, { source: "portal" });
  }
  return json({ deactivated: result.removed });
}

async function ownedActiveLicense(request: Request, env: Env) {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return { error: fail("not_authenticated", "Sign in to manage activation keys.", 401) } as const;
  const setupError = portalSetupGate(auth, "managing activation keys");
  if (setupError) return { error: setupError } as const;
  const data = await readJson(request);
  const licenseId = str(data.license_id);
  const license = await findLicenseById(env.DB, licenseId);
  if (!license || license.customer_id !== auth.customer.id) return { error: fail("not_found", "Licence not found.", 404) } as const;
  if (license.status !== "active") return { error: fail("license_inactive", "This licence is not active.", 403) } as const;
  return { auth, license } as const;
}

async function makeStoredActivationKey(env: Env, licenseId: string, generation: number) {
  const key = generateActivationKey();
  const encrypted = await encryptActivationKey(env.ACTIVATION_KEY_ENCRYPTION_KEY ?? "", key);
  return { key, row: { license_id: licenseId, generation,
    verifier_hash: await hashCode(env.VERIFICATION_PEPPER, key), ciphertext: encrypted.ciphertext, nonce: encrypted.nonce } };
}

async function portalActivationKeyEnsure(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const owned = await ownedActiveLicense(request, env);
  if ("error" in owned && owned.error) return owned.error;
  let stored = await findActivationKeyByLicense(env.DB, owned.license.id);
  if (!stored) {
    const generated = await makeStoredActivationKey(env, owned.license.id, 1);
    try { await saveActivationKey(env.DB, generated.row); }
    catch { /* Another concurrent request may have created it. */ }
    stored = await findActivationKeyByLicense(env.DB, owned.license.id);
  }
  if (!stored) throw new Error("activation key creation failed");
  return json({ exists: true, generation: stored.generation, created_at: stored.created_at, rotated_at: stored.rotated_at });
}

async function portalActivationKeyReveal(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const owned = await ownedActiveLicense(request, env);
  if ("error" in owned && owned.error) return owned.error;
  const stored = await findActivationKeyByLicense(env.DB, owned.license.id);
  if (!stored) return fail("not_created", "Create an activation key first.", 404);
  const key = await decryptActivationKey(env.ACTIVATION_KEY_ENCRYPTION_KEY ?? "", stored.ciphertext, stored.nonce);
  return json({ key, generation: stored.generation });
}

async function portalActivationKeyRegenerate(request: Request, env: Env): Promise<Response> {
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const owned = await ownedActiveLicense(request, env);
  if ("error" in owned && owned.error) return owned.error;
  const stored = await findActivationKeyByLicense(env.DB, owned.license.id);
  if (!stored) return fail("not_created", "Create an activation key first.", 404);
  const generated = await makeStoredActivationKey(env, owned.license.id, stored.generation + 1);
  const disconnected = await rotateActivationKey(env.DB, owned.license.id, generated.row.generation,
    generated.row.verifier_hash, generated.row.ciphertext, generated.row.nonce);
  await logEvent(env.DB, "activation_key_regenerated", owned.license.id, { disconnected, generation: generated.row.generation });
  return json({ key: generated.key, generation: generated.row.generation, disconnected_devices: disconnected });
}

async function portalDeviceDetails(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to view device details.", 401);
  const setupError = portalSetupGate(auth, "viewing device details");
  if (setupError) return setupError;
  const deviceId = new URL(request.url).searchParams.get("device_id") ?? "";
  if (!/^dev_[A-Za-z0-9]{16,80}$/.test(deviceId)) return fail("invalid_input", "Missing or malformed device.");
  const details = await deviceDetailsForCustomer(env.DB, auth.customer.id, deviceId);
  return details ? json(details) : fail("not_found", "Device not found.", 404);
}

async function portalDeleteDevice(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to manage devices.", 401);
  const setupError = portalSetupGate(auth, "managing devices");
  if (setupError) return setupError;
  if (!portalMutationAllowed(request, env)) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  const deviceId = str(data.device_id);
  if (!/^dev_[A-Za-z0-9]{16,80}$/.test(deviceId)) return fail("invalid_input", "Missing or malformed device.");
  const result = await deleteDeactivatedDeviceForCustomer(env.DB, auth.customer.id, deviceId);
  if (!result.deleted) return fail("not_deactivated", "Only a deactivated computer can be deleted.", 409);
  await logEvent(env.DB, "device_history_deleted", result.licenseId, { source: "portal" });
  return json({ deleted: true });
}

async function portalLogout(request: Request, env: Env): Promise<Response> {
  const token = portalToken(request, env);
  if (token) await revokePortalSession(env.DB, await sha256(token));
  return jsonWithClearedPortalSession(env, { logged_out: true });
}

async function portalRetryLjrDelivery(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in to retry licence delivery.", 401);
  const setupError = portalSetupGate(auth, "retrying licence delivery");
  if (setupError) return setupError;
  if (!(await portalPasswordMutationAllowed(request, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null))) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request); const orderId = str(data.order_id);
  const order = await findLjrOrderById(env.DB, orderId);
  if (!order || order.customer_id !== auth.customer.id) return fail("not_found", "Objednávka nebyla nalezena.", 404);
  if (!order.stripe_checkout_session_id || !env.STRIPE_SECRET_KEY) return fail("delivery_unavailable", "Dodání zatím nelze opakovat.", 409);
  const session = await stripeApi(env.STRIPE_SECRET_KEY).getCheckoutSession(order.stripe_checkout_session_id);
  if (session.payment_status !== "paid") return fail("payment_pending", "Platba ještě není potvrzená.", 409);
  await handleLjrCheckoutCompleted(env, { id: `portal_retry_${order.id}_${now()}`, type: "checkout.session.completed", data: { object: session } });
  return json({ retried: true });
}

async function longJumpReplayCatalog(env: Env): Promise<Response> {
  if (!env.STRIPE_SECRET_KEY) return fail("catalog_unavailable", "Aktuální ceny nejsou dočasně dostupné.", 503);
  try {
    const api = stripeApi(env.STRIPE_SECRET_KEY);
    const entries = await Promise.all([
      [env.STRIPE_PRICE_LIFETIME, "lifetime"] as const,
      [env.STRIPE_PRICE_SUBSCRIPTION, "subscription"] as const,
    ].filter(([id]) => Boolean(id)).map(async ([priceId, licenseType]) => {
      const price = await api.getPrice(priceId);
      const product = typeof price.product === "object" && price.product ? price.product : {};
      return { price_id: price.id ?? priceId, product_id: typeof price.product === "string" ? price.product : product.id ?? null,
        product_name: typeof product.name === "string" ? product.name : "LongJumpReplay",
        license_type: licenseType, amount_minor: Number.isInteger(price.unit_amount) ? price.unit_amount : null,
        currency: String(price.currency ?? "czk").toLowerCase(), recurring: Boolean(price.recurring), device_limit: settings(env).maxDevices,
        offline_verification_days: Math.round(settings(env).offlineWindowSeconds / 86400),
        subscription_grace_days: Math.round(settings(env).subscriptionGraceSeconds / 86400),
        tax_notice: LJR_TAX_NOTICE, delivery: "online account and licence activation",
        policy_versions: LJR_POLICY_VERSIONS };
    }));
    return json({ product: PRODUCT_ID, items: entries, support_email: LJR_SUPPORT_EMAIL });
  } catch {
    return fail("catalog_unavailable", "Aktuální ceny nejsou dočasně dostupné.", 503);
  }
}

async function longJumpReplayCheckout(request: Request, env: Env): Promise<Response> {
  const origin = request.headers.get("Origin");
  if (origin && !new Set(["https://tomaspisar.cz", "https://www.tomaspisar.cz", env.PORTAL_ORIGIN]).has(origin)) return fail("forbidden", "This request is not allowed.", 403);
  const [max, window] = rateLimits(env).checkout;
  if (!(await rateLimit(env.DB, `checkout:${clientKey(request)}`, max, window))) return fail("rate_limited", "Příliš mnoho pokusů o zahájení platby. Zkuste to později.", 429);
  const data = await readJson(request);
  const email = normaliseEmail(str(data.email));
  const priceId = str(data.price_id);
  const idempotencyKey = str(data.idempotency_key || request.headers.get("X-Idempotency-Key"));
  if ((email && !EMAIL_PATTERN.test(email)) || !idempotencyKey || !/^[A-Za-z0-9_-]{16,100}$/.test(idempotencyKey)) return fail("invalid_input", "Neplatné údaje objednávky.", 422);
  if (data.accepted_purchase_terms !== true || data.immediate_delivery_requested !== true || data.withdrawal_rights_acknowledged !== true) return fail("legal_acceptance_required", "Před platbou potvrďte podmínky nákupu, okamžitou aktivaci a příslušné poučení o odstoupení.", 422);
  if (!env.STRIPE_SECRET_KEY || ![env.STRIPE_PRICE_LIFETIME, env.STRIPE_PRICE_SUBSCRIPTION].includes(priceId)) return fail("invalid_product", "Tento produkt není dostupný.", 422);
  const existing = await findLjrOrderByIdempotency(env.DB, idempotencyKey);
  if (existing?.stripe_checkout_session_id && env.STRIPE_SECRET_KEY) {
    try {
      const session = await stripeApi(env.STRIPE_SECRET_KEY).getCheckoutSession(existing.stripe_checkout_session_id);
      if (typeof session.url === "string" && session.url.startsWith("https://checkout.stripe.com/")) return json({ url: session.url, order_id: existing.id, idempotent: true });
    } catch { /* return a safe retry response below */ }
  }
  if (existing) return fail("checkout_in_progress", "Objednávka se zpracovává. Zkuste to za chvíli.", 409);
  const price = await stripeApi(env.STRIPE_SECRET_KEY).getPrice(priceId);
  const amount = Number(price.unit_amount);
  const currency = String(price.currency ?? "").toLowerCase();
  if (!Number.isInteger(amount) || !currency) return fail("invalid_price", "Cena produktu není správně nastavena.", 503);
  const licenseType = licenseTypeForPrice(env, priceId);
  if (!licenseType) return fail("invalid_product", "Tento produkt není dostupný.", 422);
  const timestamp = now();
  const order = await createLjrOrder(env.DB, {
    id: randomId("ljr_order"), customer_id: null, email, product_id: PRODUCT_ID,
    stripe_product_id: typeof price.product === "string" ? price.product : (price.product?.id ?? null), stripe_price_id: priceId,
    product_name: typeof price.product === "object" && price.product?.name ? String(price.product.name) : "LongJumpReplay",
    license_type: licenseType, displayed_price_minor: amount, currency, tax_notice: LJR_TAX_NOTICE,
    purchase_terms_version: LJR_POLICY_VERSIONS.purchase, eula_version: LJR_POLICY_VERSIONS.eula,
    refund_policy_version: LJR_POLICY_VERSIONS.refund, privacy_policy_version: LJR_POLICY_VERSIONS.privacy,
    consent_version: LJR_POLICY_VERSIONS.consent, terms_accepted_at: timestamp,
    immediate_delivery_requested_at: timestamp, withdrawal_acknowledged_at: timestamp,
    consent_ip: bounded(request.headers.get("CF-Connecting-IP"), 64), consent_user_agent: bounded(request.headers.get("User-Agent"), 300),
    idempotency_key: idempotencyKey, created_at: timestamp,
  });
  try {
    const session = await stripeApi(env.STRIPE_SECRET_KEY).createLongJumpReplayCheckout({
      priceId, mode: licenseType === "subscription" ? "subscription" : "payment", email, orderId: order.id, licenseType,
      successUrl: `${env.PORTAL_ORIGIN}/dashboard/billing?order=${encodeURIComponent(order.id)}`,
      cancelUrl: "https://tomaspisar.cz/products/long-jump-replay/#buy", policyVersions: LJR_POLICY_VERSIONS,
    });
    await updateLjrOrderCheckout(env.DB, order.id, session.id);
    await appendLjrOrderEvent(env.DB, order.id, "checkout_created", null, { stripe_session_id: session.id });
    return json({ url: session.url, order_id: order.id });
  } catch {
    await updateLjrOrder(env.DB, order.id, { delivery_status: "failed" });
    await appendLjrOrderEvent(env.DB, order.id, "checkout_creation_failed", null);
    return fail("checkout_unavailable", "Platbu se nepodařilo zahájit. Zkuste to znovu.", 502);
  }
}

async function handleLjrCheckoutCompleted(env: Env, event: StripeEvent): Promise<void> {
  const session = event.data.object;
  const order = (session.metadata?.order_id && await findLjrOrderById(env.DB, String(session.metadata.order_id))) || await findLjrOrderBySession(env.DB, session.id);
  if (!order) return;
  if (order.license_id && order.status === "paid") return;
  if (session.payment_status && session.payment_status !== "paid") { await updateLjrOrder(env.DB, order.id, { status: "payment_failed" }); return; }
  const email = normaliseEmail(String(session.customer_details?.email ?? session.customer_email ?? order.email));
  if (!EMAIL_PATTERN.test(email)) throw new Error("Paid checkout has no valid delivery email");
  const customer = await upsertCustomer(env.DB, email, session.customer ?? null);
  const subscriptionId = session.subscription ?? null;
  let license = order.license_id ? await findLicenseById(env.DB, order.license_id) : null;
  if (!license && subscriptionId) license = await findLicenseBySubscription(env.DB, subscriptionId);
  let periodEnd: number | null = null;
  if (order.license_type === "subscription" && subscriptionId && env.STRIPE_SECRET_KEY) {
    try { periodEnd = (await stripeApi(env.STRIPE_SECRET_KEY).getSubscription(subscriptionId)).current_period_end ?? null; } catch { /* subscription event will resync */ }
  }
  if (!license) license = await createLicense(env.DB, { customerId: customer.id, type: order.license_type, maxDevices: settings(env).maxDevices, stripeCustomerId: session.customer ?? null, stripeSubscriptionId: subscriptionId, stripePriceId: order.stripe_price_id, currentPeriodEnd: periodEnd });
  await updateLjrOrder(env.DB, order.id, { email, customer_id: customer.id, stripe_customer_id: session.customer ?? null, payment_intent_id: session.payment_intent ?? null, stripe_subscription_id: subscriptionId, license_id: license.id, status: "paid", delivery_status: "delivered", entitlement_status: "active", paid_at: now(), receipt_reference: session.invoice ?? session.payment_intent ?? null });
  await appendLjrOrderEvent(env.DB, order.id, "licence_delivered", event.id, { license_id: license.id });
  try {
    await mailer(env).send(email, longJumpReplayOrderConfirmationEmail({ orderId: order.id, productName: order.product_name, licenseType: order.license_type, priceMinor: order.displayed_price_minor, currency: order.currency, paidAt: now(), deliveryUrl: `${env.PORTAL_ORIGIN}/dashboard/billing`, purchaseUrl: "https://tomaspisar.cz/legal/longjumpreplay-purchases/", eulaUrl: "https://tomaspisar.cz/legal/longjumpreplay-eula/", refundUrl: "https://tomaspisar.cz/legal/longjumpreplay-refunds/", privacyUrl: "https://tomaspisar.cz/products/long-jump-replay/privacy/", supportEmail: LJR_SUPPORT_EMAIL, receiptReference: session.invoice ?? session.payment_intent ?? null }));
    await updateLjrOrder(env.DB, order.id, { confirmation_status: "sent" });
  } catch { await updateLjrOrder(env.DB, order.id, { confirmation_status: "failed" }); }
}

async function handleLjrFinancialEvent(env: Env, event: StripeEvent): Promise<void> {
  const object = event.data.object;
  const paymentIntent = String(object.payment_intent ?? object.id ?? "");
  const order = await findLjrOrderByPaymentIntent(env.DB, paymentIntent);
  if (!order) return;
  const status = event.type === "charge.refunded" || event.type === "charge.refund.updated" ? (object.amount_refunded && object.amount_refunded < object.amount ? "partially_refunded" : "refunded") : event.type === "charge.dispute.created" ? "disputed" : event.type === "charge.dispute.closed" ? (object.status === "lost" ? "dispute_lost" : "dispute_won") : order.status;
  await updateLjrOrder(env.DB, order.id, { status, refund_status: event.type.startsWith("charge.refund") ? status : order.refund_status, dispute_status: event.type.startsWith("charge.dispute") ? String(object.status ?? "opened") : order.dispute_status });
  await appendLjrOrderEvent(env.DB, order.id, event.type, event.id, { stripe_object_id: object.id });
}

function longJumpReplayCorsHeaders(request: Request, env: Env): Headers {
  const headers = new Headers();
  const origin = request.headers.get("Origin");
  const allowed = new Set(["https://tomaspisar.cz", "https://www.tomaspisar.cz", env.PORTAL_ORIGIN]);
  if (origin && allowed.has(origin)) {
    headers.set("Access-Control-Allow-Origin", origin);
    headers.set("Access-Control-Allow-Headers", "Content-Type, X-Idempotency-Key");
    headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    headers.set("Vary", "Origin");
  }
  return headers;
}

function withLongJumpReplayCors(response: Response, request: Request, env: Env): Response {
  const headers = new Headers(response.headers);
  longJumpReplayCorsHeaders(request, env).forEach((value, key) => headers.set(key, value));
  return new Response(response.body, { status: response.status, headers });
}

async function portalDataExport(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in before requesting your data.", 401);
  if (env.PORTAL_PRODUCT === 'economysuite') return economySuite(new Request(new URL('/api/economysuite/export', request.url), request), env, { authenticate: async () => auth, mutation: async () => true });
  const [profile, licenses, devices, orders] = await Promise.all([
    findPortalProfile(env.DB, auth.customer.id),
    listLicensesForCustomer(env.DB, auth.customer.id),
    listDevicesForCustomer(env.DB, auth.customer.id),
    listLjrOrdersForCustomer(env.DB, auth.customer.id),
  ]);
  await env.DB.prepare("INSERT INTO privacy_requests(id,customer_id,type,created_at,detail) VALUES(?,?,?,?,'self_service_export')").bind(crypto.randomUUID(), auth.customer.id, "export", now()).run();
  return json({ exported_at: now(), customer: { id: auth.customer.id, email: auth.customer.email }, profile, licenses, devices, orders: orders.map(publicLjrOrder), policy_versions: LJR_POLICY_VERSIONS });
}

async function portalDeletionRequest(request: Request, env: Env): Promise<Response> {
  const auth = await authenticatedPortal(request, env);
  if (!auth) return fail("not_authenticated", "Sign in before requesting account deletion.", 401);
  if (!(await portalPasswordMutationAllowed(request, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null))) return fail("forbidden", "This request is not allowed.", 403);
  const data = await readJson(request);
  if (!(await verifyPassword(passwordFrom(data, "password"), auth.credential?.password_hash || ""))) return fail("invalid_password", "The password is incorrect.", 401);
  const existing = await env.DB.prepare("SELECT id FROM privacy_requests WHERE customer_id=? AND type='deletion' AND status='open' LIMIT 1").bind(auth.customer.id).first<{ id: string }>();
  const id = existing?.id || crypto.randomUUID();
  if (!existing) await env.DB.prepare("INSERT INTO privacy_requests(id,customer_id,type,created_at,detail) VALUES(?,?,?,?,'user_requested')").bind(id, auth.customer.id, "deletion", now()).run();
  return json({ requested: true, request_id: id, message: "Your deletion request is recorded. Payment, accounting, security and contractual records may need to be retained where required by law." });
}

/* ------------------------------------------------------------------ Router */

export default {
  async fetch(request: Request, bindings: Env): Promise<Response> {
    let env = bindings;
    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    try {
      const legacyMinecraft = legacyMinecraftLocation(request);
      if (legacyMinecraft) return new Response(null, { status: 308, headers: { Location: legacyMinecraft, 'Cache-Control': 'no-store' } });
      const legacyBridge = url.hostname === 'account.tomaspisar.cz' && /^\/api\/economysuite\/(bridge\/|stripe\/webhook)/.test(path);
      if (url.hostname === 'account.tomaspisar.cz' && !legacyBridge) {
        if (path.startsWith('/api/')) return fail('retired_domain', 'Use the product account domain.', 410);
        return new Response(null, { status: 301, headers: { Location: retiredAccountLocation(request), 'Cache-Control': 'no-store' } });
      }
      const product = requestProduct(request, bindings);
      const minecraftHost = isMinecraftHost(url.hostname);
      const portalHost = minecraftHost || url.hostname === 'ljr.tomaspisar.cz'
        || (bindings.ENVIRONMENT !== 'production' && [bindings.PORTAL_ORIGIN, bindings.ECONOMYSUITE_PORTAL_ORIGIN].includes(url.origin));
      if ((url.hostname === 'ljr.tomaspisar.cz' && path.startsWith('/api/economysuite/'))
          || (minecraftHost && path.startsWith('/api/') && !path.startsWith('/api/economysuite/') && !AUTH_PATHS.has(path))) return fail('not_found', 'Not found', 404);
      if (product === 'economysuite' && path.startsWith('/api/portal/') && !AUTH_PATHS.has(path)) return fail('not_found', 'Not found', 404);
      if (path.startsWith('/api/portal/') || path.startsWith('/api/economysuite/') || portalHost) env = accountEnv(bindings, product);
      if (product === 'economysuite' && bindings.ECONOMYSUITE_ACCOUNTS_READY === 'false'
          && (path.startsWith('/api/portal/') || (path.startsWith('/api/economysuite/') && !/^\/api\/economysuite\/(bridge\/|stripe\/webhook|catalog$|leaderboard$)/.test(path)))) {
        return fail('account_migration', 'Minecraft account migration is in progress. Please try again shortly.', 503);
      }
      if (path.startsWith('/api/economysuite/')) {
        if (request.method === 'OPTIONS') return withPortalCors(new Response(null, { status: 204 }), request, env);
        if (request.method === 'POST' && isCoordinatedBridgeRequest(url.pathname)) {
          const coordinator = bindings.ECONOMYSUITE_BRIDGE_COORDINATOR;
          if (coordinator) return withPortalCors(await coordinator.getByName('pantheon').fetch(request), request, env);
          if (bindings.ENVIRONMENT === 'production')
            return withPortalCors(fail('bridge_unavailable', 'Bridge synchronization is unavailable.', 503), request, env);
        }
        const response = await economySuite(request, env, {
          authenticate: (r) => authenticatedPortal(r, env),
          mutation: async (r) => { const auth = await authenticatedPortal(r, env); return Boolean(auth && await portalPasswordMutationAllowed(r, env, auth.session.token_hash, auth.session.csrf_token_hash ?? null)); },
        });
        return withPortalCors(response, request, env);
      }
      if (request.method === "OPTIONS" && path.startsWith("/api/longjumpreplay/")) return withLongJumpReplayCors(new Response(null, { status: 204 }), request, env);
      if (portalHost && !path.startsWith('/api/')) {
        const page = await portalPage(request, env, url.pathname);
        if (page) return page;
        return env.ASSETS.fetch(request);
      }
      if (request.method === "OPTIONS" && path === "/api/contact") {
        if (!acceptsContactOrigin(request)) {
          return new Response(null, { status: 403 });
        }
        return withContactCors(new Response(null, { status: 204 }), request);
      }
      if (request.method === "OPTIONS" && path.startsWith("/api/portal/")) {
        return withPortalCors(new Response(null, { status: 204 }), request, env);
      }
      if (path === "/health" && request.method === "GET") {
        return json({ ok: true, service: "longjumpreplay-licensing", product: PRODUCT_ID });
      }
      if (path === "/api/portal/account" && request.method === "GET") {
        return withPortalCors(await portalAccount(request, env), request, env);
      }
      if (path === "/api/longjumpreplay/catalog" && request.method === "GET") return withLongJumpReplayCors(await longJumpReplayCatalog(env), request, env);
      if (path === "/api/portal/data-export" && request.method === "GET") {
        return withPortalCors(await portalDataExport(request, env), request, env);
      }
      if (path === "/api/portal/device-details" && request.method === "GET") {
        return withPortalCors(await portalDeviceDetails(request, env), request, env);
      }
      if (path === "/api/contact" && request.method === "POST") {
        return withContactCors(await contact(request, env), request);
      }
      if (request.method !== "POST") return fail("not_found", "Not found", 404);

      let response: Response;
      switch (path) {
        case "/api/longjumpreplay/checkout":
          response = await longJumpReplayCheckout(request, env);
          break;
        case "/api/stripe/webhook":
          response = await handleWebhook(request, env);
          break;
        case "/api/license/request-code":
          response = await requestCode(request, env);
          break;
        case "/api/license/verify-code":
          response = await verifyCode(request, env);
          break;
        case "/api/license/activate":
          response = await activate(request, env);
          break;
        case "/api/license/activate-key":
          response = await activateWithKey(request, env);
          break;
        case "/api/license/pairing/start":
          response = await startDevicePairing(request, env);
          break;
        case "/api/license/pairing/status":
          response = await pairingStatus(request, env);
          break;
        case "/api/license/verify":
          response = await verify(request, env);
          break;
        case "/api/license/deactivate-device":
          response = await deactivate(request, env);
          break;
        case "/api/portal/request-code":
          response = await requestCode(request, env, "portal");
          break;
        case "/api/portal/verify-code":
          response = await verifyCode(request, env, "portal");
          break;
        case "/api/portal/register/request-code":
          response = await portalRegistrationRequestCode(request, env);
          break;
        case "/api/portal/register/verify-code":
          response = await portalRegistrationVerifyCode(request, env);
          break;
        case "/api/portal/register/complete":
          response = await portalRegistrationComplete(request, env);
          break;
        case "/api/portal/profile":
          response = await portalProfileUpdate(request, env);
          break;
        case "/api/portal/password/login":
          response = await portalPasswordLogin(request, env);
          break;
        case "/api/portal/password/enroll":
          response = await portalPasswordEnroll(request, env);
          break;
        case "/api/portal/password/change":
          response = await portalPasswordChange(request, env);
          break;
        case "/api/portal/password/reset/request":
          response = await portalPasswordResetRequest(request, env);
          break;
        case "/api/portal/password/reset":
          response = await portalPasswordReset(request, env);
          break;
        case "/api/portal/logout":
          response = await portalLogout(request, env);
          break;
        case "/api/portal/account/deletion-request":
          response = await portalDeletionRequest(request, env);
          break;
        case "/api/portal/billing":
          response = await portalBilling(request, env);
          break;
        case "/api/portal/order/retry-delivery":
          response = await portalRetryLjrDelivery(request, env);
          break;
        case "/api/portal/additional-computers":
          response = await portalAdditionalComputers(request, env);
          break;
        case "/api/portal/deactivate-device":
          response = await portalDeactivateDevice(request, env);
          break;
        case "/api/portal/delete-device":
          response = await portalDeleteDevice(request, env);
          break;
        case "/api/portal/activation-key/ensure":
          response = await portalActivationKeyEnsure(request, env);
          break;
        case "/api/portal/activation-key/reveal":
          response = await portalActivationKeyReveal(request, env);
          break;
        case "/api/portal/activation-key/regenerate":
          response = await portalActivationKeyRegenerate(request, env);
          break;
        case "/api/portal/pairing/inspect":
          response = await portalPairingInspect(request, env);
          break;
        case "/api/portal/pairing/confirm":
          response = await portalPairingConfirm(request, env);
          break;
        case "/api/portal/pairing/view":
          response = await portalPairingView(request, env);
          break;
        case "/api/portal/pairing/approve":
          response = await portalPairingApprove(request, env);
          break;
        case "/api/portal/pairing/decline":
          response = await portalPairingDecline(request, env);
          break;
        case "/api/portal/pairing/result":
          response = await portalPairingResult(request, env);
          break;
        default:
          response = fail("not_found", "Not found", 404);
      }
      return path.startsWith("/api/portal/") || path.startsWith("/api/economysuite/") ? withPortalCors(response, request, env)
        : path.startsWith("/api/longjumpreplay/") ? withLongJumpReplayCors(response, request, env) : response;
    } catch (error) {
      // Never surface internals. The message is logged, not returned.
      if (error instanceof InvalidJsonError) {
        const response = fail("invalid_input", "Send a valid JSON object and try again.");
        return path === "/api/contact" ? withContactCors(response, request)
          : path.startsWith("/api/portal/") || path.startsWith("/api/economysuite/") ? withPortalCors(response, request, env)
          : path.startsWith("/api/longjumpreplay/") ? withLongJumpReplayCors(response, request, env) : response;
      }
      console.error("unhandled", error instanceof Error ? error.message : "unknown");
      const response = fail("server_error", "Something went wrong. Please try again.", 500);
      return path === "/api/contact" ? withContactCors(response, request)
        : path.startsWith("/api/portal/") || path.startsWith("/api/economysuite/") ? withPortalCors(response, request, env)
        : path.startsWith("/api/longjumpreplay/") ? withLongJumpReplayCors(response, request, env) : response;
    }
  },
  async scheduled(_controller: ScheduledController, env: Env): Promise<void> {
    const removed = await purgeOldDeviceActivity(env.DB, now() - 365 * 86400);
    if (removed) console.log("purged device activity", removed);
  },
} satisfies ExportedHandler<Env>;
