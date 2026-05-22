/**
 * Console HTTP client（带 API Key）。
 *
 * 控制台目前与后端共域，开发期通过 vite proxy 转发。
 */
import axios from "axios";

const apiKey = (import.meta.env.VITE_CHUANYI_ADMIN_KEY as string | undefined) || "";
const baseURL = (import.meta.env.VITE_CHUANYI_API_BASE as string | undefined) || "/";

export const http = axios.create({
  baseURL,
  timeout: 30_000,
  headers: apiKey ? { Authorization: `Bearer ${apiKey}` } : {},
});

http.interceptors.response.use(
  (resp) => resp,
  (err) => {
    if (err?.response?.data?.detail?.message) {
      err.uiMessage = err.response.data.detail.message;
    } else {
      err.uiMessage = err.message || "请求失败";
    }
    return Promise.reject(err);
  },
);
