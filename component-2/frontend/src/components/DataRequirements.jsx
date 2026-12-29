import { useState } from "react";
import { postJson } from "../api.js";

// Component 1's SRS has no data requirements. This box lets Qwen write them from the
// functional requirements; the user checks and edits them before the class diagram is made.
// "?" = the SRS check cannot read that line (it is still sent to Qwen).
export default function DataRequirements({ srs, value, setValue }) {
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (/^\s*DR-\d+\s*:/m.test(srs)) return null;      // the SRS already has data requirements

  async function derive() {
    setBusy(true);
    setError("");
    try {
      const res = await postJson("/derive-dr", { srs });
      setRows(res.understood);
      setValue(res.drs.join("\n"));
    } catch (e) {
      setError(String(e.message || e));
    }
    setBusy(false);
  }

  return (
    <div className="panel">
      <h3>Data requirements</h3>
      <p className="hint">This SRS has no data requirements. Qwen can write them from the functional requirements; check and edit them before you generate.</p>
      <button className="primary" onClick={derive} disabled={busy || !srs.trim()}>
        {busy ? "Writing…" : "Write data requirements"}
      </button>
      {error && <p className="error">{error}</p>}
      {value && (
        <>
          <textarea className="mono" rows={8} value={value} onChange={(e) => setValue(e.target.value)} />
          <ul className="hint">
            {rows.map((r) => (
              <li key={r.line}>{r.understood ? "✓" : "?"} {r.line}</li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
