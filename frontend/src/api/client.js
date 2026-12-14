import axios from "axios";
import { getToken } from "./auth";

// In production set VITE_API_URL (for example https://blood-donor-api.onrender.com).
// Without it the app talks to the backend on your own computer.
const baseURL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

const api = axios.create({ baseURL });

// Send the login token with every request
api.interceptors.request.use((config) => {
  const token = getToken();
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export default api;