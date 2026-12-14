import { readPackage, screenshots, ZIP_NAME } from "@/lib/module";
import type { StoreReport } from "@/lib/types";

export async function ModuleProof({ report }: { report: StoreReport | null }) {
  const pack = await readPackage();
  const same = report !== null && report.zipSha256 === pack.sha256;
  const checks: [boolean, string, string][] = report
    ? [
        [report.checks.active, "El plugin está activo", `is_plugin_active(), versión ${report.plugin}`],
        [report.checks.enabled, "WooCommerce lo registra como método de pago", `pasarela «${report.checks.gateway}», habilitada`],
        [report.checks.blocks, "Compatible con el checkout por bloques", "declarado como cart_checkout_blocks"],
        [report.checks.hpos, "Compatible con pedidos de alto rendimiento", "declarado como custom_order_tables (HPOS)"],
        [report.checks.scheduled, "Revisa pagos pendientes en segundo plano", "tarea programada en Action Scheduler"],
        [report.checks.encrypted, "La llave del comercio se guarda cifrada", "libsodium, nunca en texto plano"],
      ]
    : [];

  return (
    <>
      <section className="ledger" aria-labelledby="package-title">
        <h2 id="package-title">El entregable</h2>
        <div className="package">
          <div>
            <a className="download" href={`/${ZIP_NAME}`} download>
              Descargar {ZIP_NAME}
            </a>
            <p className="quiet">
              {pack.kilobytes} KB. En tu WordPress: Plugins › Añadir nuevo › Subir plugin.
            </p>
            <p className="mono">SHA-256 {pack.sha256}</p>
            {report && (
              <p className={`line ${same ? "ok" : "off"}`}>
                {same
                  ? "Coincide con el archivo instalado en la tienda que cobra aquí."
                  : "No coincide con el archivo instalado en la tienda."}
              </p>
            )}
          </div>
          <div>
            <p className="quiet">Contenido del zip</p>
            <ul className="files">
              {pack.files.map((f) => (
                <li key={f.name}>
                  <span className="mono">{f.name.replace("codi-gateway-woo/", "")}</span>
                  <span>{(f.bytes / 1024).toFixed(1)} KB</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {checks.length > 0 && (
        <section className="ledger" aria-labelledby="checks-title">
          <h2 id="checks-title">Lo que WordPress responde ahora mismo</h2>
          <ul className="checks">
            {checks.map(([ok, label, detail]) => (
              <li key={label}>
                <span className={`mark ${ok ? "ok" : "off"}`}>{ok ? "Sí" : "No"}</span>
                <div>
                  <p>{label}</p>
                  <p className="quiet">{detail}</p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="ledger" aria-labelledby="shots-title">
        <h2 id="shots-title">Así se ve dentro de WordPress</h2>
        <p className="quiet">Capturas de la misma instalación que atiende esta página.</p>
        <div className="shots">
          {screenshots().map((s) => (
            <figure key={s.file}>
              <figcaption>
                <strong>{s.title}</strong>
                <span>{s.text}</span>
              </figcaption>
              <a href={`/capturas/${s.file}`}>
                {/* eslint-disable-next-line @next/next/no-img-element -- captura estática propia */}
                <img src={`/capturas/${s.file}`} alt={`${s.title}: ${s.text}`} width={s.width} height={s.height} loading="lazy" />
              </a>
            </figure>
          ))}
        </div>
      </section>

      <section className="ledger" aria-labelledby="install-title">
        <h2 id="install-title">Para usarlo en tu tienda</h2>
        <ol className="steps">
          <li>Despliega el backend incluido en el proyecto en tu cuenta de AWS y carga tu llave de Pey.</li>
          <li>Instala el zip en WordPress 6.5 o superior con WooCommerce y PHP 8.1 o superior.</li>
          <li>En los ajustes de pago, pega la URL de tu backend y tu llave de comercio.</li>
        </ol>
        <p className="quiet">
          Para desarrolladores: expone las acciones <code>codi_woo_charge_created</code> y <code>codi_woo_paid</code>, y
          el filtro <code>codi_woo_concept</code>.
        </p>
      </section>
    </>
  );
}
