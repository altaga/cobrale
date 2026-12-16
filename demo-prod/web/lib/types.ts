export type StoreReport = {
  checkedAt: number;
  ready: boolean;
  latencyMs: number;
  wordpress: string;
  woocommerce: string;
  plugin: string;
  zipSha256: string;
  checks: {
    active: boolean;
    gateway: string;
    enabled: boolean;
    hpos: boolean;
    blocks: boolean;
    scheduled: boolean;
    encrypted: boolean;
  };
  orders: { number: string; amount: number; wooStatus: string; transactionId: string; paidAt: number }[];
  earlier: { amount: number; status: string; transactionId: string; paidAt: number }[];
};

export type NewCharge = { ticket: string; number: string; amount: number; expiresAt: number; method: "qr" | "push"; qrImage: string };

export type OrderState = { paid: boolean; wooStatus: string; transactionId: string; paidAt: number };

export type Result<T> = { ok: true; data: T } | { ok: false; message: string };
