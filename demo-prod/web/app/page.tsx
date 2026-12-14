import { connection } from "next/server";
import { mxn, statusOf, when } from "@/lib/format";
import { readReport } from "@/lib/store";
import type { StoreReport } from "@/lib/types";
import { Hero } from "./brand";
import { ChargePanel } from "./charge-panel";
import { ModuleProof } from "./module-proof";

export const maxDuration = 60;

function Status({ value }: { value: string }) {
  const [tone, label] = statusOf(value);
  return <span className={`mark ${tone}`}>{label}</span>;
}

export default async function Page() {
  await connection();
  let report: StoreReport | null = null;
  try {
    report = await readReport();
  } catch {
    report = null;
  }

  return (
    <>
    <Hero title="Un plugin de WordPress real que cobra con CoDi" />
    <main className="sheet">
    <div className="wrap">

      <div className="split">
        <div className="story">
          <p className="lede">
            Descarga el zip, míralo instalado y compruébalo con un centavo. El botón crea un pedido en una tienda WooCommerce con el módulo instalado. El módulo pide el cobro a su
            backend en la nube, Pey emite el QR CoDi y, cuando pagas, el pedido cambia a pagado.
          </p>

          {report ? (
            <>
              <p className={`pulse ${report.ready ? "ok" : "off"}`}>
                {report.ready
                  ? `Tienda y backend de producción respondieron hace un momento: ${when(report.checkedAt)}, ${report.latencyMs} ms.`
                  : "La tienda responde, pero el backend de cobros no está completo. Las compras están pausadas."}
              </p>
              <dl className="specs">
                <div>
                  <dt>WordPress</dt>
                  <dd>{report.wordpress}</dd>
                </div>
                <div>
                  <dt>WooCommerce</dt>
                  <dd>{report.woocommerce}</dd>
                </div>
                <div>
                  <dt>Módulo</dt>
                  <dd>{report.plugin}</dd>
                </div>
                <div className="wide">
                  <dt>SHA-256 del zip instalado</dt>
                  <dd className="mono">{report.zipSha256}</dd>
                </div>
              </dl>
            </>
          ) : (
            <p className="pulse off" role="alert">
              La tienda no está disponible en este momento. Vuelve a cargar la página en unos minutos.
            </p>
          )}
        </div>

        <ChargePanel enabled={report?.ready === true} />
      </div>

      <ModuleProof report={report} />

      {report && (
        <section className="ledger" aria-labelledby="orders-title">
          <h2 id="orders-title">Pedidos en la tienda</h2>
          {report.orders.length === 0 ? (
            <p className="quiet">Todavía no hay pedidos. El tuyo aparecerá aquí.</p>
          ) : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Pedido</th>
                    <th scope="col">Monto</th>
                    <th scope="col">Estado en WooCommerce</th>
                    <th scope="col">Transacción de Pey</th>
                    <th scope="col">Pagado</th>
                  </tr>
                </thead>
                <tbody>
                  {report.orders.map((o) => (
                    <tr key={o.number}>
                      <td>{o.number}</td>
                      <td>{mxn(o.amount)}</td>
                      <td>
                        <Status value={o.wooStatus} />
                      </td>
                      <td className="mono">{o.transactionId || "—"}</td>
                      <td>{when(o.paidAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {report && report.earlier.length > 0 && (
        <section className="ledger" aria-labelledby="earlier-title">
          <h2 id="earlier-title">Pagos anteriores en el mismo backend</h2>
          <p className="quiet">
            Cobros reales hechos antes de la instalación actual de la tienda: desde esta página o directamente contra el
            backend. Su estado se consulta al cargar la página.
          </p>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Monto</th>
                  <th scope="col">Estado</th>
                  <th scope="col">Transacción de Pey</th>
                  <th scope="col">Pagado</th>
                </tr>
              </thead>
              <tbody>
                {report.earlier.map((o) => (
                  <tr key={o.transactionId}>
                    <td>{mxn(o.amount)}</td>
                    <td>
                      <Status value={o.status} />
                    </td>
                    <td className="mono">{o.transactionId || "—"}</td>
                    <td>{when(o.paidAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <footer>
        Para verificarlo por fuera: tu banco muestra el cargo y la transacción de Pey lleva el identificador de la tabla.
      </footer>
    </div>
    </main>
    </>
  );
}
