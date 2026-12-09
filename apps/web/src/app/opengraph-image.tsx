import { ImageResponse } from "next/og";

import { AUTHOR, SITE_DESCRIPTION, SITE_NAME, SITE_URL } from "@/lib/site";

/**
 * The image shown when a link to the site is shared (LinkedIn, Slack…). Generated at build time,
 * with no external service. The image renderer cannot read CSS variables, so the colours below
 * copy the dark theme of src/styles/tokens.css; keep them in step. It shows no numbers: a shared
 * image is never refreshed, so any market value on it would go stale.
 */
const DARK = {
  background: "#0b0f14",
  surface: "#11171e",
  border: "#263241",
  foreground: "#e6edf3",
  textSecondary: "#a9b4c2",
  muted: "#8592a3",
  primary: "#6ea8fe",
  primaryForeground: "#0b0f14",
};
const MARKETS = [
  { name: "Gas", color: "#39c5cf" },
  { name: "LNG", color: "#5b9cf5" },
  { name: "Power", color: "#b392f0" },
  { name: "Crude", color: "#d6a56b" },
  { name: "Products", color: "#f0883e" },
  { name: "LPG", color: "#ef7fc0" },
  { name: "Freight", color: "#b5c27a" },
];
const FEATURES = [
  "Forecasts scored live",
  "Hourly power prices",
  "Weather ensembles",
  "Five-year norms",
];

export const alt = `${SITE_NAME}: ${SITE_DESCRIPTION}`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpengraphImage() {
  const host = new URL(SITE_URL).host;
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        background: DARK.background,
        color: DARK.foreground,
      }}
    >
      {/* One stripe per market, in the site's commodity colours. */}
      <div style={{ display: "flex", flexDirection: "column", width: 14, height: "100%" }}>
        {MARKETS.map((m) => (
          <div key={m.name} style={{ flex: 1, background: m.color }} />
        ))}
      </div>
      <div
        style={{
          flex: 1,
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          padding: "60px 72px 52px 66px",
        }}
      >
        <div style={{ display: "flex", flexDirection: "column", gap: 26 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 22 }}>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                width: 84,
                height: 84,
                borderRadius: 20,
                background: DARK.primary,
                color: DARK.primaryForeground,
                fontSize: 40,
                fontWeight: 700,
                letterSpacing: -1,
              }}
            >
              CS
            </div>
            <div style={{ fontSize: 76, fontWeight: 700, letterSpacing: -2 }}>{SITE_NAME}</div>
          </div>
          <div style={{ fontSize: 36, color: DARK.textSecondary, maxWidth: 940, lineHeight: 1.3 }}>
            {SITE_DESCRIPTION}
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>
            {MARKETS.map((m) => (
              <div
                key={m.name}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 10,
                  fontSize: 25,
                  padding: "8px 18px",
                  border: `2px solid ${DARK.border}`,
                  borderRadius: 999,
                  background: DARK.surface,
                }}
              >
                <div style={{ width: 13, height: 13, borderRadius: 999, background: m.color }} />
                {m.name}
              </div>
            ))}
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div style={{ display: "flex", fontSize: 23, color: DARK.muted }}>
            {FEATURES.join("   ·   ")}
          </div>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              borderTop: `2px solid ${DARK.border}`,
              paddingTop: 20,
              fontSize: 25,
            }}
          >
            <div style={{ color: DARK.primary }}>{host}</div>
            <div style={{ color: DARK.textSecondary }}>{`Built by ${AUTHOR.name}`}</div>
          </div>
        </div>
      </div>
    </div>,
    size,
  );
}
