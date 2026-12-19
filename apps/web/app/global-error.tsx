"use client";

import "./globals.css";

/*
 * The root layout itself failed, so there are no translations or providers here: plain Russian
 * (the owner's language) with the way back. Inline colours: the theme class may be missing.
 */
export default function GlobalError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="ru">
      <body style={{ minHeight: "100dvh", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "system-ui, sans-serif", background: "#f2f2f5", color: "#1c1c1e" }}>
        <title>moloko — ошибка</title>
        <div style={{ maxWidth: 360, padding: 16, textAlign: "center", display: "flex", flexDirection: "column", gap: 12 }}>
          <h1 style={{ fontSize: 18, fontWeight: 600 }}>moloko не смог открыть страницу</h1>
          <p style={{ fontSize: 14, opacity: 0.7 }}>Что-то сломалось при загрузке. Попробуйте ещё раз или вернитесь в чат.</p>
          <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
            <button type="button" onClick={() => retry()} style={{ minHeight: 44, padding: "0 16px", borderRadius: 8, border: "1px solid #ccc", background: "white" }}>
              Попробовать снова
            </button>
            {/* A full load, not a client navigation: the app around this page is broken. */}
            {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
            <a href="/chat" style={{ minHeight: 44, padding: "0 16px", borderRadius: 999, background: "#1c1c1e", color: "white", display: "inline-flex", alignItems: "center", textDecoration: "none" }}>
              Открыть чат
            </a>
          </div>
        </div>
      </body>
    </html>
  );
}
