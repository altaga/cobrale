import type { Metadata, Viewport } from "next";
import { IBM_Plex_Mono, Schibsted_Grotesk } from "next/font/google";
import "./globals.css";

const sans = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-sans" });
const mono = IBM_Plex_Mono({ subsets: ["latin"], weight: ["400"], variable: "--font-mono" });

export const metadata: Metadata = {
  title: "CoDi Gateway para WooCommerce en producción",
  description: "Compra de prueba real con el módulo CoDi para WooCommerce.",
};

export const viewport: Viewport = { colorScheme: "light", themeColor: "#ff9a76" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="es-MX" className={`${sans.variable} ${mono.variable}`}>
      <body>{children}</body>
    </html>
  );
}
