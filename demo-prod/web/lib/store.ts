import "server-only";
import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import QRCode from "qrcode";
import type { NewCharge, OrderState, StoreReport } from "./types";

/**
 * Única salida hacia la tienda WooCommerce. La URL y el secreto solo existen aquí,
 * en el servidor. Cada petición va firmada (HMAC-SHA256 con hora y nonce).
 */

export class StoreError extends Error {
  constructor(readonly status: number) {
    super(`store ${status}`);
  }
}

function config() {
  const raw = process.env.STORE_URL ?? "";
  const secret = process.env.STORE_SECRET ?? "";
  if (secret.length < 32) throw new StoreError(503);
  let url: URL;
  try {
    url = new URL(raw);
  } catch {
    throw new StoreError(503);
  }
  const loopback = url.hostname === "127.0.0.1" || url.hostname === "localhost";
  if (url.username || url.password || (url.protocol !== "https:" && !(url.protocol === "http:" && loopback))) {
    throw new StoreError(503);
  }
  return { origin: url.origin, secret };
}

async function call(method: "GET" | "POST", route: `/codi-prueba/v1/${string}`, body = ""): Promise<unknown> {
  const { origin, secret } = config();
  const ts = Math.floor(Date.now() / 1000).toString();
  const nonce = randomBytes(16).toString("hex");
  const bodyHash = createHash("sha256").update(body).digest("hex");
  const signature = createHmac("sha256", secret)
    .update([ts, nonce, method, route, bodyHash].join("\n"))
    .digest("hex");

  let response: Response;
  try {
    response = await fetch(`${origin}/wp-json${route}`, {
      method,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(25_000),
      body: body || undefined,
      headers: {
        Accept: "application/json",
        ...(body ? { "Content-Type": "application/json" } : {}),
        "User-Agent": "codi-woo-prueba",
        "X-Codi-Ts": ts,
        "X-Codi-Nonce": nonce,
        "X-Codi-Signature": signature,
      },
    });
  } catch {
    throw new StoreError(502);
  }
  if (!response.ok) throw new StoreError(response.status);
  try {
    return await response.json();
  } catch {
    throw new StoreError(502);
  }
}

const text = (v: unknown, max = 80) => (typeof v === "string" ? v.slice(0, max) : "");
const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const obj = (v: unknown) => (v && typeof v === "object" ? (v as Record<string, unknown>) : {});
const list = (v: unknown) => (Array.isArray(v) ? v.map(obj) : []);

/** Proyección explícita: al navegador solo llegan estos campos. */
export async function readReport(): Promise<StoreReport> {
  const raw = obj(await call("GET", "/codi-prueba/v1/estado"));
  return {
    checkedAt: num(raw.checkedAt),
    ready: raw.ready === true,
    latencyMs: num(raw.latencyMs),
    wordpress: text(raw.wordpress, 20),
    woocommerce: text(raw.woocommerce, 20),
    plugin: text(raw.plugin, 20),
    zipSha256: text(raw.zipSha256, 64),
    checks: {
      active: obj(raw.checks).active === true,
      gateway: text(obj(raw.checks).gateway, 40),
      enabled: obj(raw.checks).enabled === true,
      hpos: obj(raw.checks).hpos === true,
      blocks: obj(raw.checks).blocks === true,
      scheduled: obj(raw.checks).scheduled === true,
      encrypted: obj(raw.checks).encrypted === true,
    },
    orders: list(raw.orders).slice(0, 8).map((o) => ({
      number: text(o.number, 20),
      amount: num(o.amount),
      wooStatus: text(o.wooStatus, 20),
      transactionId: text(o.transactionId, 40),
      paidAt: num(o.paidAt),
    })),
    earlier: list(raw.earlier).slice(0, 8).map((o) => ({
      amount: num(o.amount),
      status: text(o.status, 20),
      transactionId: text(o.transactionId, 40),
      paidAt: num(o.paidAt),
    })),
  };
}

function ticketFor(orderId: number): string {
  const mac = createHmac("sha256", config().secret).update(`ticket:${orderId}`).digest("base64url");
  return `${orderId}.${mac}`;
}

export function orderFromTicket(ticket: unknown): number | null {
  if (typeof ticket !== "string" || ticket.length > 80) return null;
  const match = /^(\d{1,12})\.[A-Za-z0-9_-]{43}$/.exec(ticket);
  if (!match) return null;
  const id = Number(match[1]);
  const expected = Buffer.from(ticketFor(id));
  const given = Buffer.from(ticket);
  return expected.length === given.length && timingSafeEqual(expected, given) ? id : null;
}

export async function createOrder(method: "qr" | "push", phone: string): Promise<NewCharge> {
  const body = JSON.stringify(method === "push" ? { method, phone } : { method });
  const raw = obj(await call("POST", "/codi-prueba/v1/pedidos", body));
  const id = num(raw.id);
  const qr = text(raw.qrString, 2000);
  if (!id || raw.method !== method || (method === "qr" && !qr)) throw new StoreError(502);
  return {
    ticket: ticketFor(id),
    number: text(raw.number, 20),
    amount: num(raw.amount),
    expiresAt: num(raw.expiresAt),
    method,
    qrImage: method === "qr" ? await QRCode.toDataURL(qr, { width: 640, margin: 2, errorCorrectionLevel: "M" }) : "",
  };
}

export async function readOrder(id: number): Promise<OrderState> {
  const raw = obj(await call("GET", `/codi-prueba/v1/pedidos/${id}`));
  return {
    paid: raw.paid === true,
    wooStatus: text(raw.wooStatus, 20),
    transactionId: text(raw.transactionId, 40),
    paidAt: num(raw.paidAt),
  };
}
