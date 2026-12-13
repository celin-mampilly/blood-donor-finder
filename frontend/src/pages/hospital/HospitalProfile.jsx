import { useEffect, useState } from "react";
import api from "../../api/client";
import { Icon } from "../donor/components";
import { CITIES } from "../donor/donorData";
import { messageFrom } from "./hospitalApi";

const PHONE_RE = /^\+?[0-9\s-]{10,15}$/;

const toForm = (h) => ({ city: h.city || "", address: h.address || "", phone: h.phone || "" });

function Field({ label, htmlFor, error, full, children }) {
  return (
    <div
      className={`pf__field${error ? " pf__field--error" : ""}`}
      style={full ? { gridColumn: "1 / -1" } : undefined}
    >
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {error && <p className="pf__error" role="alert">{error}</p>}
    </div>
  );
}

function validate(f) {
  const e = {};
  if (!f.city) e.city = "Select your city.";
  if (f.address.trim().length < 5) e.address = "Enter the full hospital address (street, area and PIN code).";
  if (!PHONE_RE.test(f.phone)) e.phone = "Enter a valid phone number.";
  return e;
}

export default function HospitalProfile() {
  const [hospital, setHospital] = useState(null);
  const [form, setForm] = useState(null);
  const [errors, setErrors] = useState({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [label, setLabel] = useState(""); // what the map matched, shown right after a save
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.get("/hospitals/me")
      .then(({ data }) => {
        if (cancelled) return;
        setHospital(data);
        setForm(toForm(data));
      })
      .catch((err) => { if (!cancelled) setError(messageFrom(err)); });
    return () => { cancelled = true; };
  }, []);

  if (!hospital || !form) {
    return (
      <>
        <div className="page-head"><div><h1>Hospital profile</h1></div></div>
        {error ? <p className="notice notice--warn">{error}</p> : <p>Loading...</p>}
      </>
    );
  }

  const dirty = JSON.stringify(form) !== JSON.stringify(toForm(hospital));
  const set = (name) => (e) => {
    setSaved(false);
    setForm((f) => ({ ...f, [name]: e.target.value }));
  };
  const cities = CITIES.includes(form.city) || !form.city ? CITIES : [form.city, ...CITIES];
  const located = hospital.location_found;
  const mapUrl = located
    ? `https://www.openstreetmap.org/?mlat=${hospital.latitude}&mlon=${hospital.longitude}#map=17/${hospital.latitude}/${hospital.longitude}`
    : "";

  async function save(ev) {
    ev.preventDefault();
    setError("");
    const found = validate(form);
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    setSaving(true);
    try {
      const { data } = await api.put("/hospitals/me", {
        city: form.city,
        address: form.address.trim(),
        phone: form.phone.replace(/[\s-]/g, ""),
      });
      setHospital(data);
      setForm(toForm(data));
      setLabel(data.location_label || "");
      setSaved(true);
    } catch (err) {
      setError(messageFrom(err));
    } finally {
      setSaving(false);
    }
  }

  function cancel() {
    setForm(toForm(hospital));
    setErrors({});
    setError("");
  }

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Hospital profile</h1>
          <p>Your address decides which donors we alert. Keep it accurate.</p>
        </div>
        <span className={`notice${dirty ? " notice--warn" : ""}`}>
          <Icon name={dirty ? "info" : "check"} size={14} />
          {dirty ? "You have unsaved changes." : "Your profile is up to date."}
        </span>
      </div>

      {!located && (
        <p className="notice notice--warn">
          <Icon name="info" size={14} /> We don't have a location for your hospital yet, so requests
          can't reach donors. Save a correct address below.
        </p>
      )}

      <div className="profile">
        <form className="card pf" onSubmit={save} noValidate>
          <h2>Hospital details</h2>
          <p className="pf__sub">Name and licence number are verified by an admin and can't be changed here.</p>

          <div className="pf__grid">
            <Field label="Hospital name" htmlFor="name">
              <input id="name" value={hospital.hospital_name} disabled readOnly />
            </Field>
            <Field label="Work email" htmlFor="email">
              <input id="email" value={hospital.email} disabled readOnly />
            </Field>
            <Field label="Licence number" htmlFor="licence">
              <input id="licence" value={hospital.license_no || ""} disabled readOnly />
            </Field>
            <Field label="Phone number" htmlFor="phone" error={errors.phone}>
              <input id="phone" type="tel" value={form.phone} onChange={set("phone")} />
            </Field>
            <Field label="City" htmlFor="city" error={errors.city}>
              <select id="city" value={form.city} onChange={set("city")}>
                <option value="">Select</option>
                {cities.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </Field>
            <Field label="Hospital address" htmlFor="address" full error={errors.address}>
              <input
                id="address"
                autoComplete="street-address"
                placeholder="Street, area, city and PIN code"
                value={form.address}
                onChange={set("address")}
              />
            </Field>
          </div>

          {error && <p className="pf__error" role="alert">{error}</p>}

          <div className="pf__foot">
            <p>When you change the address we look it up on the map again. If it can't be found, nothing is saved.</p>
            <div className="actions">
              <button type="button" className="btn btn--ghost" onClick={cancel} disabled={!dirty || saving}>
                Cancel
              </button>
              <button type="submit" className="btn btn--primary" disabled={(!dirty && located) || saving}>
                {saving ? "Looking up address..." : "Save changes"}
              </button>
            </div>
          </div>
        </form>

        <div className="profile__side">
          <section className="card">
            <h2>{located ? "Location confirmed" : "Location not set"}</h2>
            {located ? (
              <>
                <p>
                  Requests reach donors within {hospital.match_radius_km} km of this point.
                  Please check that it is your hospital.
                </p>
                {saved && label && <p><strong>Matched:</strong> {label}</p>}
                <p>
                  {Number(hospital.latitude).toFixed(5)}, {Number(hospital.longitude).toFixed(5)}
                </p>
                <a className="link" href={mapUrl} target="_blank" rel="noreferrer">
                  View on map <Icon name="arrow" size={13} />
                </a>
              </>
            ) : (
              <p>Once your address is found, you'll see the location here to confirm.</p>
            )}
          </section>
        </div>
      </div>
    </>
  );
}