
import axios from "axios";
import * as SecureStore from "expo-secure-store";
import { router } from "expo-router";

const API_BASE_URL =
  process.env.EXPO_PUBLIC_API_URL?.trim() ||
  "https://healthcare-ai-backend-hv3a.onrender.com";

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
});

api.interceptors.request.use(async (config) => {
  const token = await SecureStore.getItemAsync("access_token");

  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  return config;
});

let sessionCleanup: Promise<void> | null = null;

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (axios.isAxiosError(error) && error.response?.status === 401) {
      if (!sessionCleanup) {
        sessionCleanup = Promise.all([
          SecureStore.deleteItemAsync("access_token"),
          SecureStore.deleteItemAsync("user_role"),
          SecureStore.deleteItemAsync("user_name"),
          SecureStore.deleteItemAsync("patient_profile"),
          SecureStore.deleteItemAsync("doctor_profile"),
        ]).then(() => {
          router.replace("/");
        }).finally(() => {
          sessionCleanup = null;
        });
      }
      await sessionCleanup;
    }

    return Promise.reject(error);
  }
);

export default api;
