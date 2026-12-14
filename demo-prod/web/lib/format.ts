const dateTime = new Intl.DateTimeFormat("es-MX", {
  timeZone: "America/Mexico_City",
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

const money = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });

export const when = (epoch: number) => (epoch ? dateTime.format(epoch * 1000) : "—");
export const mxn = (amount: number) => `${money.format(amount)} MXN`;

const STATUS: Record<string, [tone: "ok" | "wait" | "off", label: string]> = {
  paid: ["ok", "Pagado"],
  processing: ["ok", "Pagado"],
  completed: ["ok", "Completado"],
  pending: ["wait", "Pendiente"],
  "on-hold": ["wait", "Esperando pago"],
  cancelled: ["off", "Cancelado"],
  failed: ["off", "Fallido"],
};

export const statusOf = (status: string) => STATUS[status] ?? (["off", status || "Sin dato"] as const);
