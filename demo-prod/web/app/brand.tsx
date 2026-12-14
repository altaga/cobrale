/** Identidad de esta demo: símbolo e ilustración propios. */
export function Logo() {
  return (
    <svg viewBox="0 0 64 64" aria-hidden="true">
      <rect width="64" height="64" rx="18" fill="var(--surface)" />
      <rect x="11" y="11" width="19" height="19" rx="5" fill="var(--brand)" />
      <rect x="11" y="34" width="19" height="19" rx="5" fill="var(--brand)" />
      <rect x="34" y="34" width="19" height="19" rx="5" fill="var(--brand-mid)" />
      <rect x="36.5" y="8.5" width="18" height="18" rx="5" fill="var(--spark)" transform="rotate(12 45.5 17.5)" />
      <rect x="17" y="17" width="7" height="7" rx="2" fill="var(--surface)" />
      <rect x="17" y="40" width="7" height="7" rx="2" fill="var(--surface)" />
    </svg>
  );
}

export function Art() {
  return (
    <svg viewBox="0 0 160 120" className="art" aria-hidden="true">
      <ellipse cx="80" cy="108" rx="52" ry="7" fill="var(--text)" opacity="0.14" />
      <rect x="40" y="24" width="82" height="82" rx="14" fill="var(--surface)" stroke="var(--text)" strokeWidth="3" />
      <g fill="var(--surface)" stroke="var(--text)" strokeWidth="5">
        <rect x="52" y="36" width="22" height="22" rx="4" />
        <rect x="52" y="72" width="22" height="22" rx="4" />
      </g>
      <rect x="88" y="72" width="22" height="22" rx="4" fill="var(--brand)" stroke="var(--text)" strokeWidth="3" />
      <rect x="94" y="12" width="30" height="30" rx="7" fill="var(--spark)" stroke="var(--text)" strokeWidth="3" transform="rotate(14 109 27)" />
      <path d="M22 44l10 4M28 24l7 8M140 56l-10 3" stroke="var(--surface)" strokeWidth="5" strokeLinecap="round" />
    </svg>
  );
}

export function Hero({ title }: { title: string }) {
  return (
    <header className="hero">
      <div className="wrap hero-grid">
        <p className="brand">
          <Logo />
          <span>
            CoDi Gateway<small>para WooCommerce</small>
          </span>
        </p>
        <h1>{title}</h1>
        <Art />
      </div>
    </header>
  );
}
