"use server";

import { createOrder, orderFromTicket, readOrder, StoreError } from "@/lib/store";
import type { NewCharge, OrderState, Result } from "@/lib/types";

/**
 * Cada Server Action es un POST público. Next rechaza orígenes cruzados; el límite de
 * pedidos nuevos lo aplica la tienda, que es quien guarda el estado. Los errores
 * internos nunca llegan al navegador.
 */

export async function startCharge(method: unknown, phone: unknown): Promise<Result<NewCharge>> {
  const kind = method === "push" ? "push" : "qr";
  const mobile = kind === "push" && typeof phone === "string" ? phone : "";
  if (kind === "push" && !/^\d{10}$/.test(mobile)) return { ok: false, message: "Escribe tu celular a 10 dígitos." };
  try {
    return { ok: true, data: await createOrder(kind, mobile) };
  } catch (error) {
    const status = error instanceof StoreError ? error.status : 500;
    console.error("startCharge", status);
    return {
      ok: false,
      message:
        status === 429
          ? "Se generaron demasiados cobros en poco tiempo. Espera unos minutos."
          : "La tienda no pudo crear el cobro. Inténtalo de nuevo.",
    };
  }
}

export async function checkCharge(ticket: string): Promise<Result<OrderState>> {
  const id = orderFromTicket(ticket);
  if (!id) return { ok: false, message: "Este cobro ya no es válido. Genera uno nuevo." };
  try {
    return { ok: true, data: await readOrder(id) };
  } catch (error) {
    console.error("checkCharge", error instanceof StoreError ? error.status : 500);
    return { ok: false, message: "No se pudo consultar la tienda. Se reintenta solo." };
  }
}
