import { useEffect, useState } from "react";
import api from "../../api/client";

export { messageFrom } from "../hospital/hospitalApi";

export const fetchAdminSummary = () => api.get("/admin/summary").then((r) => r.data);
export const fetchAdminHospitals = (state) =>
  api.get("/admin/hospitals", { params: { state } }).then((r) => r.data);
export const setHospitalAccess = (id, action) =>
  api.patch(`/admin/hospitals/${id}`, { action }).then((r) => r.data);

// Alerts about requests nobody has filled
export const fetchAlerts = () => api.get("/admin/alerts").then((r) => r.data);
export const markAlertRead = (id) => api.post(`/admin/alerts/${id}/read`).then((r) => r.data);
export const markAllAlertsRead = () => api.post("/admin/alerts/read-all").then((r) => r.data);

// Number of unread alerts, refreshed every 30 seconds
export function useAlertCount() {
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    let off = false;
    const load = () =>
      api.get("/admin/alerts/count")
        .then((r) => { if (!off) setUnread(r.data.unread || 0); })
        .catch(() => {});
    load();
    const timer = setInterval(load, 30000);
    return () => { off = true; clearInterval(timer); };
  }, []);
  return unread;
}