import api from "../../api/client";

export async function fetchSupplyDemand() {
  const { data } = await api.get("/admin/analytics/supply-demand");
  return data;
}

// Turn a failed request into a short message for the admin
export function errorMessage(err) {
  if (!err.response) return "Cannot reach the server. Check that the backend is running.";
  const detail = err.response.data?.detail;
  if (typeof detail === "string") return detail;
  return "Something went wrong. Please try again.";
}
