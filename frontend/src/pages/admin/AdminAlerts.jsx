import { useCallback, useEffect, useState } from "react";
import { Icon } from "../donor/components";
import { fetchAlerts, markAlertRead, markAllAlertsRead, messageFrom } from "./adminApi";
import { formatDateTime } from "../hospital/hospitalApi";

export default function AdminAlerts() {
  const [alerts, setAlerts] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    fetchAlerts()
      .then(setAlerts)
      .catch((err) => setError(messageFrom(err)));
  }, []);

  useEffect(() => {
    load();
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [load]);

  async function read(id) {
    try {
      await markAlertRead(id);
      load();
    } catch (err) {
      setError(messageFrom(err));
    }
  }

  async function readAll() {
    try {
      await markAllAlertsRead();
      load();
    } catch (err) {
      setError(messageFrom(err));
    }
  }

  const unread = (alerts || []).filter((a) => !a.is_read).length;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Alerts</h1>
          <p>Raised automatically when a blood request stays unfilled after reminders and a wider search.</p>
        </div>
        <div className="page-head__side">
          {unread > 0 && (
            <button type="button" className="btn btn--ghost" onClick={readAll}>
              <Icon name="check" size={14} /> Mark all read
            </button>
          )}
        </div>
      </div>

      {error && <p className="notice notice--warn hl__pending">{error}</p>}

      <section className="card">
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>When</th>
                <th>Request</th>
                <th>Alert</th>
                <th>Request now</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {alerts === null && !error && (
                <tr><td colSpan={5} className="empty-cell">Loading...</td></tr>
              )}
              {alerts !== null && alerts.length === 0 && (
                <tr><td colSpan={5} className="empty-cell">No alerts. Every request is being filled in time.</td></tr>
              )}
              {(alerts || []).map((a) => (
                <tr key={a.id} style={a.is_read ? { opacity: 0.6 } : undefined}>
                  <td>{formatDateTime(a.created_at)}</td>
                  <td>
                    <strong>{a.request_id ? `REQ-${a.request_id}` : "-"}</strong>
                    <small>{a.hospital || ""}{a.blood_group ? ` · ${a.blood_group}` : ""}</small>
                  </td>
                  <td>{a.message}</td>
                  <td>
                    <span className={a.request_status === "Open" ? "status--open" : "status--closed"}>
                      {a.request_status || "-"}
                    </span>
                  </td>
                  <td>
                    {!a.is_read && (
                      <button type="button" className="btn btn--ghost" onClick={() => read(a.id)}>
                        Mark read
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