import { ImageResponse } from "next/og";

// The preview shown when a dashboard link is shared on WhatsApp, X or Facebook. Built once at build
// time from this file (no outside fonts or images), so sharing a link loads nothing from elsewhere.
export const alt = "ShineEye compares a fake INEC web address with the real one, letter by letter.";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// An invented example: the real address, and a copy with its first letter swapped for the digit 1.
const REAL = "inecnigeria.org";
const FAKE = "1necnigeria.org";

export default function OpenGraphImage() {
  const cell = 62;
  const box = (ch: string, kind: "real" | "same" | "changed", i: number) => (
    <div
      key={`${kind}-${i}`}
      style={{
        width: cell, height: cell + 10, display: "flex", alignItems: "center", justifyContent: "center",
        fontSize: 40, fontWeight: 700, marginRight: 6,
        border: kind === "changed" ? "4px solid #5b2c83" : "2px solid #9fb8aa",
        background: kind === "changed" ? "#efe4f8" : "#ffffff",
        color: kind === "real" ? "#0b6e4f" : kind === "changed" ? "#5b2c83" : "#13231b",
      }}
    >
      {ch}
    </div>
  );
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", background: "#eaf2ec", padding: "56px 64px", color: "#13231b" }}>
        <div style={{ display: "flex", fontSize: 34, fontWeight: 700, color: "#06402d" }}>ShineEye</div>
        <div style={{ display: "flex", fontSize: 64, fontWeight: 800, lineHeight: 1.05, marginTop: 18, maxWidth: 1000 }}>
          Is that INEC website real? Check it letter by letter.
        </div>
        <div style={{ display: "flex", flexDirection: "column", marginTop: 48 }}>
          <div style={{ display: "flex" }}>{[...REAL].map((ch, i) => box(ch, "real", i))}</div>
          <div style={{ display: "flex", marginTop: 8 }}>
            {[...FAKE].map((ch, i) => box(ch, ch === REAL[i] ? "same" : "changed", i))}
          </div>
        </div>
        <div style={{ display: "flex", fontSize: 26, color: "#4a5a51", marginTop: 34 }}>
          Top: the real INEC address. Bottom: a fake with one letter swapped.
        </div>
      </div>
    ),
    size,
  );
}
