import { useCallback, useEffect, useState } from "react";
import { BloodChip, Icon } from "../donor/components";
import {
  BLOOD_GROUPS,
  closeEnquiry,
  createEnquiry,
  fetchReceived,
  fetchSent,
  formatDateTime,
  messageFrom,
  replyEnquiry,
} from "./hospitalApi";

const REPLY_LABEL = {
  Pending: "Waiting",
  Available: "Has stock",
  Unavailable: "No stock",
};

function ReplyBadge({ status }) {
  if (status === "Available") return <span className="status status--ok">{REPLY_LABEL[status]}</span>;
  if (status === "Pending") return <span className="status--open">{REPLY_LABEL[status]}</span>;
  return <span className="status--closed">{REPLY_LABEL[status] || status}</span>;
}

export default function Stock() {
  const [sent, setSent] = useState(null);
  const [received, setReceived] = useState(null);
  const [error, setError] = useState("");
  const [info, setInfo] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ blood_group: "", units_needed: 1, note: "" });
  const [drafts, setDrafts] = useState({}); // enquiry id -> { units, message }

  const load = useCallback(() => {
    Promise.all([fetchSent(), fetchReceived()])
      .then(([s, r]) => {
        setSent(s);
        setReceived(r);
      })
      .catch((err) => setError(messageFrom(err)));
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [load]);

  const setField = (name) => (e) => setForm((f) => ({ ...f, [name]: e.target.value }));
  const draftOf = (id) => drafts[id] || { units: "", message: "" };
  const setDraft = (id, name, value) =>
    setDrafts((d) => ({ ...d, [id]: { ...draftOf(id), [name]: value } }));

  async function submit(ev) {
    ev.preventDefault();
    setError("");
    setInfo("");
    if (!form.blood_group) return setError("Please choose a blood group.");
    setBusy(true);
    try {
      const made = await createEnquiry({
        blood_group: form.blood_group,
        units_needed: Number(form.units_needed),
        note: form.note.trim() || null,
      });
      setInfo(
        made.contacted === 0
          ? `No other approved hospitals found within ${made.radius_km} km, so nobody was contacted.`
          : `Sent to ${made.contacted} hospital${made.contacted === 1 ? "" : "s"} within ${made.radius_km} km.`
      );
      setForm({ blood_group: "", units_needed: 1, note: "" });
      load();
    } catch (err) {
      setError(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function answer(id, status) {
    setError("");
    setInfo("");
    const d = draftOf(id);
    if (status === "Available" && !(Number(d.units) >= 1)) {
      return setError("Enter how many units you have.");
    }
    setBusy(true);
    try {
      await replyEnquiry(id, {
        status,
        units_available: status === "Available" ? Number(d.units) : null,
        message: (d.message || "").trim() || null,
      });
      load();
    } catch (err) {
      setError(messageFrom(err));
    } finally {
      setBusy(false);
    }
  }

  async function close(id) {
    if (!window.confirm("Close this enquiry? Hospitals can no longer answer it.")) return;
    setError("");
    try {
      await closeEnquiry(id);
      load();
    } catch (err) {
      setError(messageFrom(err));
    }
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Stock enquiries</h1>
          <p>Ask nearby hospitals whether they have a blood group in stock, and answer theirs.</p>
        </div>
      </div>

      {error && <p className="notice notice--warn hl__pending">{error}</p>}
      {info && <p className="notice hl__pending">{info}</p>}

      <section className="card rq-card">
        <h2>Ask nearby hospitals</h2>
        <form onSubmit={submit} noValidate>
          <div className="rq-grid">
            <label className="rq-field">
              <span>Blood group *</span>
              <select value={form.blood_group} onChange={setField("blood_group")}>
                <option value="">Select</option>
                {BLOOD_GROUPS.map((g) => <option key={g} value={g}>{g}</option>)}
              </select>
            </label>
            <label className="rq-field">
              <span>Units needed * (1 to 20)</span>
              <input type="number" min={1} max={20} value={form.units_needed} onChange={setField("units_needed")} />
            </label>
          </div>
          <label className="rq-field">
            <span>Note (optional)</span>
            <input
              type="text"
              maxLength={300}
              value={form.note}
              onChange={setField("note")}
              placeholder="e.g. Needed for surgery tonight, please call"
            />
          </label>
          <div className="rq-actions">
            <button type="submit" className="btn btn--primary" disabled={busy}>
              {busy ? "Sending..." : "Send to nearby hospitals"}
            </button>
          </div>
        </form>
      </section>

      <section className="card">
        <h2>Enquiries from other hospitals</h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>From</th>
                <th>Blood</th>
                <th>Units</th>
                <th>Received</th>
                <th>Your answer</th>
              </tr>
            </thead>
            <tbody>
              {received === null && !error && (
                <tr><td colSpan={5} className="empty-cell">Loading...</td></tr>
              )}
              {received !== null && received.length === 0 && (
                <tr><td colSpan={5} className="empty-cell">No enquiries from other hospitals yet.</td></tr>
              )}
              {(received || []).map((r) => {
                const d = draftOf(r.id);
                const open = r.enquiry_status === "Open";
                return (
                  <tr key={r.id}>
                    <td>
                      <strong>{r.hospital}</strong>
                      <small>
                        {r.city}{r.distance_km != null ? ` · ${r.distance_km} km away` : ""}
                        {r.note ? ` · ${r.note}` : ""}
                      </small>
                    </td>
                    <td><BloodChip group={r.blood_group} /></td>
                    <td>{r.units_needed}</td>
                    <td>{formatDateTime(r.created_at)}</td>
                    <td>
                      {r.my_status !== "Pending" && (
                        <>
                          <ReplyBadge status={r.my_status} />
                          {r.my_status === "Available" && (
                            <small>
                              {r.my_units} units · call {r.asker_phone || "them"}
                            </small>
                          )}
                        </>
                      )}
                      {r.my_status === "Pending" && !open && <span className="status--closed">Closed</span>}
                      {open && (
                        <div className="rq-row-actions">
                          <input
                            type="number"
                            min={1}
                            placeholder="Units"
                            aria-label="Units available"
                            style={{ width: "5.5rem" }}
                            value={d.units}
                            onChange={(e) => setDraft(r.id, "units", e.target.value)}
                          />
                          <button type="button" className="btn btn--primary" disabled={busy} onClick={() => answer(r.id, "Available")}>
                            {r.my_status === "Available" ? "Update" : "We have stock"}
                          </button>
                          <button type="button" className="btn btn--ghost" disabled={busy} onClick={() => answer(r.id, "Unavailable")}>
                            No stock
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card">
        <h2>Your enquiries</h2>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Enquiry</th>
                <th>Blood</th>
                <th>Units</th>
                <th>Answers</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {sent === null && !error && (
                <tr><td colSpan={5} className="empty-cell">Loading...</td></tr>
              )}
              {sent !== null && sent.length === 0 && (
                <tr><td colSpan={5} className="empty-cell">You haven't asked any hospital yet.</td></tr>
              )}
              {(sent || []).map((s) => (
                <tr key={s.id}>
                  <td>
                    <strong>ENQ-{s.id}</strong>
                    <small>{formatDateTime(s.created_at)} · {s.radius_km} km · {s.status}</small>
                  </td>
                  <td><BloodChip group={s.blood_group} /></td>
                  <td>{s.units_needed}</td>
                  <td>
                    <strong>{s.available} of {s.contacted} have stock</strong>
                    {s.replies.map((r) => (
                      <div key={r.hospital} className="rq-donor">
                        <span>
                          <strong>{r.hospital}</strong>
                          {r.distance_km != null ? ` · ${r.distance_km} km` : ""}
                          {r.status === "Available" && ` · ${r.units_available} units · ${r.phone || "no phone"}`}
                          {r.message ? ` · "${r.message}"` : ""}
                        </span>
                        <ReplyBadge status={r.status} />
                      </div>
                    ))}
                    {s.contacted === 0 && <small>No hospitals were in range.</small>}
                  </td>
                  <td>
                    {s.status === "Open" && (
                      <button type="button" className="btn btn--ghost" onClick={() => close(s.id)}>
                        <Icon name="check" size={13} /> Close
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}