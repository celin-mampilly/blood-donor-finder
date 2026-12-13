import { useCallback, useEffect, useMemo, useState } from "react";
import { errorMessage, fetchSupplyDemand } from "./analyticsApi";
import "./analytics.css";

const GROUPS = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"];

const TAG_TEXT = {
  shortage: (r) => `Short by ${r.shortage}`,
  balanced: () => "Covered",
  watch: () => "No eligible donors",
  no_demand: () => "No open requests",
};

const emptyRow = (group) => ({
  blood_group: group,
  donors_registered: 0,
  donors_eligible: 0,
  open_requests: 0,
  units_needed: 0,
  requests_30d: 0,
  shortage: 0,
  status: "no_demand",
});

export default function AdminAnalytics() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [city, setCity] = useState("all");

  const load = useCallback(() => {
    setLoading(true);
    setError("");
    fetchSupplyDemand()
      .then(setData)
      .catch((err) => setError(errorMessage(err)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // The eight blood groups for the chosen city (or for all cities together)
  const shown = useMemo(() => {
    if (!data) return [];
    const source = city === "all" ? data.groups : data.rows.filter((r) => r.city === city);
    const byGroup = new Map(source.map((r) => [r.blood_group, r]));
    return GROUPS.map((g) => byGroup.get(g) ?? emptyRow(g));
  }, [data, city]);

  // One line per city, most short of donors first
  const cityTotals = useMemo(() => {
    if (!data) return [];
    const map = new Map();
    for (const r of data.rows) {
      const t = map.get(r.city) ?? { city: r.city, eligible: 0, needed: 0, shortage: 0, worst: null };
      t.eligible += r.donors_eligible;
      t.needed += r.units_needed;
      t.shortage += r.shortage;
      if (r.shortage > 0 && (!t.worst || r.shortage > t.worst.shortage)) t.worst = r;
      map.set(r.city, t);
    }
    return [...map.values()].sort((a, b) => b.shortage - a.shortage || a.city.localeCompare(b.city));
  }, [data]);

  const totals = shown.reduce(
    (sum, r) => ({
      eligible: sum.eligible + r.donors_eligible,
      needed: sum.needed + r.units_needed,
      shortage: sum.shortage + r.shortage,
      groups: sum.groups + (r.status === "shortage" ? 1 : 0),
    }),
    { eligible: 0, needed: 0, shortage: 0, groups: 0 },
  );
  const max = Math.max(1, ...shown.flatMap((r) => [r.donors_eligible, r.units_needed]));
  const hasData = data && (data.rows.length > 0);
  const where = city === "all" ? "all cities" : city;

  return (
    <div className="an">
      <div className="an__head">
        <div>
          <h1>Supply and demand</h1>
          <p>Eligible donors against blood still needed, by blood group and city.</p>
        </div>
        <div className="an__controls">
          <label className="an__select">
            <span>City</span>
            <select value={city} onChange={(e) => setCity(e.target.value)} disabled={!data}>
              <option value="all">All cities</option>
              {data?.cities.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
          <button type="button" className="an__btn" onClick={load} disabled={loading}>
            {loading ? "Loading..." : "Refresh"}
          </button>
        </div>
      </div>

      {error && <p className="an__error" role="alert">{error}</p>}
      {loading && !data && <p className="an__muted">Loading the numbers...</p>}

      {data && !hasData && (
        <section className="an__card an__empty">
          There are no donors or blood requests to analyse yet.
        </section>
      )}

      {data && hasData && (
        <>
          <div className="an__stats">
            <div className="an__stat">
              <span>Eligible donors</span>
              <strong>{totals.eligible}</strong>
              <small>{where}</small>
            </div>
            <div className="an__stat">
              <span>Units still needed</span>
              <strong>{totals.needed}</strong>
              <small>on open requests</small>
            </div>
            <div className="an__stat an__stat--alert">
              <span>Total shortage</span>
              <strong>{totals.shortage}</strong>
              <small>units without an eligible donor</small>
            </div>
            <div className="an__stat">
              <span>Blood groups short</span>
              <strong>{totals.groups}</strong>
              <small>of 8</small>
            </div>
          </div>

          <section className="an__card">
            <div className="an__card-head">
              <h2>Shortage chart: {where}</h2>
              <div className="an__legend">
                <span><i className="an__dot an__dot--donors" /> Eligible donors</span>
                <span><i className="an__dot an__dot--need" /> Units needed</span>
              </div>
            </div>
            <div className="an__chart">
              {shown.map((r) => (
                <div className="an__row" key={r.blood_group}>
                  <span className="an__group">{r.blood_group}</span>
                  <div className="an__bars">
                    <div className="an__line">
                      <div className="an__track">
                        <div className="an__bar an__bar--donors" style={{ width: `${(r.donors_eligible / max) * 100}%` }} />
                      </div>
                      <b>{r.donors_eligible}</b>
                    </div>
                    <div className="an__line">
                      <div className="an__track">
                        <div className="an__bar an__bar--need" style={{ width: `${(r.units_needed / max) * 100}%` }} />
                      </div>
                      <b>{r.units_needed}</b>
                    </div>
                  </div>
                  <span className={`an__tag an__tag--${r.status}`}>{TAG_TEXT[r.status](r)}</span>
                </div>
              ))}
            </div>
          </section>

          <section className="an__card">
            <div className="an__card-head">
              <h2>Details: {where}</h2>
            </div>
            <div className="an__table-wrap">
              <table className="an__table">
                <thead>
                  <tr>
                    <th>Blood group</th>
                    <th>Registered donors</th>
                    <th>Eligible now</th>
                    <th>Open requests</th>
                    <th>Units needed</th>
                    <th>Requests, last 30 days</th>
                    <th>Shortage</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.blood_group}>
                      <th scope="row">{r.blood_group}</th>
                      <td>{r.donors_registered}</td>
                      <td>{r.donors_eligible}</td>
                      <td>{r.open_requests}</td>
                      <td>{r.units_needed}</td>
                      <td>{r.requests_30d}</td>
                      <td className={r.shortage > 0 ? "an__bad" : ""}>{r.shortage}</td>
                      <td><span className={`an__tag an__tag--${r.status}`}>{TAG_TEXT[r.status](r)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="an__card">
            <div className="an__card-head">
              <h2>Cities at a glance</h2>
            </div>
            <div className="an__table-wrap">
              <table className="an__table">
                <thead>
                  <tr>
                    <th>City</th>
                    <th>Eligible donors</th>
                    <th>Units needed</th>
                    <th>Shortage</th>
                    <th>Most urgent blood group</th>
                  </tr>
                </thead>
                <tbody>
                  {cityTotals.map((t) => (
                    <tr key={t.city}>
                      <th scope="row">{t.city}</th>
                      <td>{t.eligible}</td>
                      <td>{t.needed}</td>
                      <td className={t.shortage > 0 ? "an__bad" : ""}>{t.shortage}</td>
                      <td>{t.worst ? `${t.worst.blood_group} (short by ${t.worst.shortage})` : "None"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <p className="an__note">
            <strong>How to read this.</strong> An eligible donor is registered, available, and at least 90 days
            past their last donation. Units needed is what is still required on open requests. Shortage is
            units needed minus eligible donors of the same blood group in the same city, worked out city by
            city so a surplus in one city never hides a shortage in another. Matching can also use compatible
            blood groups (for example O- for an O+ patient), so this view is deliberately cautious. Only counts
            are shown, never donor details. Updated {new Date(data.generated_at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}.
          </p>
        </>
      )}
    </div>
  );
}
