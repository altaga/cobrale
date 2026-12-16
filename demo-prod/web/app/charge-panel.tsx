"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, useTransition } from "react";
import { mxn, statusOf, when } from "@/lib/format";
import type { NewCharge, OrderState } from "@/lib/types";
import { checkCharge, startCharge } from "./actions";

const POLL_MS = 4000;

export function ChargePanel({ enabled }: { enabled: boolean }) {
  const router = useRouter();
  const [charge, setCharge] = useState<NewCharge | null>(null);
  const [state, setState] = useState<OrderState | null>(null);
  const [error, setError] = useState("");
  const [left, setLeft] = useState(0);
  const [method, setMethod] = useState<"qr" | "push">("qr");
  const [phone, setPhone] = useState("");
  const [creating, startTransition] = useTransition();

  const paid = state?.paid === true;
  const expired = charge !== null && !paid && left <= 0;

  useEffect(() => {
    if (!charge || paid) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      const result = await checkCharge(charge.ticket).catch(() => null);
      if (!alive) return;
      if (result?.ok) {
        setError("");
        setState(result.data);
        if (result.data.paid) return router.refresh();
      } else {
        setError(result?.message ?? "Sin conexión. Se reintenta solo.");
      }
      // Tras vencer el QR se sigue mirando dos minutos por si el aviso llega tarde.
      if (Date.now() / 1000 < charge.expiresAt + 120) timer = setTimeout(poll, POLL_MS);
    };
    timer = setTimeout(poll, POLL_MS);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [charge, paid, router]);

  useEffect(() => {
    if (!charge || paid) return;
    const tick = () => setLeft(Math.max(0, Math.round(charge.expiresAt - Date.now() / 1000)));
    tick();
    const timer = setInterval(tick, 1000);
    return () => clearInterval(timer);
  }, [charge, paid]);

  const create = () =>
    startTransition(async () => {
      setError("");
      const result = await startCharge(method, phone).catch(() => null);
      if (result?.ok) {
        setState(null);
        setLeft(Math.max(0, Math.round(result.data.expiresAt - Date.now() / 1000)));
        setCharge(result.data);
        router.refresh();
      } else {
        setError(result?.message ?? "Sin conexión. Inténtalo de nuevo.");
      }
    });

  return (
    <section className="till" aria-labelledby="till-title">
      <h2 id="till-title">{charge ? `Pedido ${charge.number}` : "Compra de prueba"}</h2>
      <p className="amount">{mxn(charge?.amount ?? 0.01)}</p>

      {charge && !paid && !expired && charge.method === "push" && (
        <p className="clock">Autoriza la solicitud de pago en la app de tu banco.</p>
      )}

      {charge && !paid && !expired && charge.method === "qr" && (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element -- imagen generada en el servidor */}
          <img className="qr" src={charge.qrImage} alt={`Código QR CoDi del pedido ${charge.number}`} width={320} height={320} />
          <p className="clock">
            Escanéalo con tu banca. Vence en{" "}
            <strong>
              {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
            </strong>
          </p>
        </>
      )}

      <div role="status" aria-live="polite">
        {charge && !paid && (
          <p className="line wait">
            {expired
              ? "El cobro venció. Si ya pagaste, la confirmación todavía puede llegar."
              : `WooCommerce: ${statusOf(state?.wooStatus ?? "on-hold")[1].toLowerCase()}`}
          </p>
        )}
        {paid && state && (
          <dl className="receipt">
            <div>
              <dt>WooCommerce marcó el pedido como</dt>
              <dd>{statusOf(state.wooStatus)[1]}</dd>
            </div>
            <div>
              <dt>Transacción de Pey</dt>
              <dd className="mono">{state.transactionId}</dd>
            </div>
            <div>
              <dt>Hora (CDMX)</dt>
              <dd>{when(state.paidAt)}</dd>
            </div>
          </dl>
        )}
      </div>

      {error && (
        <p className="line off" role="alert">
          {error}
        </p>
      )}

      {(!charge || paid || expired) && (
        <fieldset className="method">
          <legend>Forma de pago</legend>
          <label>
            <input type="radio" name="method" checked={method === "qr"} onChange={() => setMethod("qr")} /> Pago CoDi QR
          </label>
          <label>
            <input type="radio" name="method" checked={method === "push"} onChange={() => setMethod("push")} /> Pago CoDi Push
          </label>
          {method === "push" && (
            <label className="phone">
              Celular (10 dígitos)
              <input
                type="tel"
                inputMode="numeric"
                autoComplete="tel-national"
                maxLength={10}
                value={phone}
                onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 10))}
              />
            </label>
          )}
        </fieldset>
      )}

      {(!charge || paid || expired) && (
        <button type="button" className="action" onClick={create} disabled={!enabled || creating || (method === "push" && phone.length !== 10)}>
          {creating ? "Creando el pedido…" : method === "push" ? "Pagar con CoDi Push" : "Pagar con CoDi QR"}
        </button>
      )}

      <p className="fine">Es un cargo real de un centavo desde tu cuenta. Esta página no hace devoluciones.</p>
    </section>
  );
}
