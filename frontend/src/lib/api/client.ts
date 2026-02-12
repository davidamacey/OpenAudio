import axios, {
  type AxiosInstance,
  type AxiosError,
  type AxiosRequestConfig,
} from "axios";

export interface ApiError {
  status: number;
  message: string;
  details?: Record<string, unknown>;
}

const API_BASE_URL = import.meta.env.VITE_API_URL || "/api/v1";
const API_TIMEOUT = 30000;

// Cached auth-disabled flag (set after first /auth/status check)
let _authDisabled: boolean | null = null;

export function setAuthDisabled(value: boolean) {
  _authDisabled = value;
}

function createApiClient(): AxiosInstance {
  const client = axios.create({
    baseURL: API_BASE_URL,
    timeout: API_TIMEOUT,
    headers: {
      "Content-Type": "application/json",
    },
  });

  client.interceptors.request.use(
    (config) => {
      if (_authDisabled) return config;
      const token =
        typeof localStorage !== "undefined"
          ? localStorage.getItem("auth_token")
          : null;
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    },
    (error) => Promise.reject(error),
  );

  // 401 interceptor: auto-refresh tokens (skip when auth disabled)
  client.interceptors.response.use(
    (response) => response,
    async (error) => {
      if (_authDisabled) return Promise.reject(error);

      const originalRequest = error.config;

      if (
        error.response?.status === 401 &&
        !originalRequest._retry &&
        !originalRequest.url?.includes("/auth/")
      ) {
        originalRequest._retry = true;

        const refreshToken =
          typeof localStorage !== "undefined"
            ? localStorage.getItem("auth_refresh_token")
            : null;

        if (refreshToken) {
          try {
            const baseUrl = import.meta.env.VITE_API_URL || "/api/v1";
            const { data } = await axios.post(`${baseUrl}/auth/refresh`, {
              refresh_token: refreshToken,
            });

            localStorage.setItem("auth_token", data.access_token);
            if (data.refresh_token) {
              localStorage.setItem("auth_refresh_token", data.refresh_token);
            }

            originalRequest.headers.Authorization = `Bearer ${data.access_token}`;
            return client(originalRequest);
          } catch {
            localStorage.removeItem("auth_token");
            localStorage.removeItem("auth_refresh_token");
            localStorage.removeItem("auth_user");
            if (typeof window !== "undefined") {
              window.location.href = "/login";
            }
            return Promise.reject(error);
          }
        }
      }

      return Promise.reject(error);
    },
  );

  // Error normalizer: convert AxiosError to ApiError
  client.interceptors.response.use(
    (response) => response,
    (error: AxiosError<{ detail?: string | string[]; message?: string }>) => {
      const detail = error.response?.data?.detail;
      const message = Array.isArray(detail)
        ? detail.join(". ")
        : detail ||
          error.response?.data?.message ||
          error.message ||
          "An unexpected error occurred";
      const apiError: ApiError = {
        status: error.response?.status || 500,
        message,
      };
      return Promise.reject(apiError);
    },
  );

  return client;
}

export const apiClient = createApiClient();

export async function get<T>(
  url: string,
  config?: AxiosRequestConfig,
): Promise<T> {
  const response = await apiClient.get<T>(url, config);
  return response.data;
}

export async function post<T>(
  url: string,
  data?: unknown,
  config?: AxiosRequestConfig,
): Promise<T> {
  const response = await apiClient.post<T>(url, data, config);
  return response.data;
}

export async function put<T>(
  url: string,
  data?: unknown,
  config?: AxiosRequestConfig,
): Promise<T> {
  const response = await apiClient.put<T>(url, data, config);
  return response.data;
}

export async function patch<T>(
  url: string,
  data?: unknown,
  config?: AxiosRequestConfig,
): Promise<T> {
  const response = await apiClient.patch<T>(url, data, config);
  return response.data;
}

export async function del<T>(
  url: string,
  config?: AxiosRequestConfig,
): Promise<T> {
  const response = await apiClient.delete<T>(url, config);
  return response.data;
}

export async function uploadFile<T>(
  url: string,
  file: File,
  onProgress?: (progress: number) => void,
  additionalData?: Record<string, string>,
): Promise<T> {
  const formData = new FormData();
  formData.append("file", file);

  if (additionalData) {
    Object.entries(additionalData).forEach(([key, value]) => {
      formData.append(key, value);
    });
  }

  const response = await apiClient.post<T>(url, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
    onUploadProgress: (progressEvent) => {
      if (onProgress && progressEvent.total) {
        const progress = Math.round(
          (progressEvent.loaded * 100) / progressEvent.total,
        );
        onProgress(progress);
      }
    },
  });

  return response.data;
}

/**
 * Extract a human-readable error message from an API error or unknown thrown value.
 */
export function getErrorMessage(
  err: unknown,
  fallback = "An unexpected error occurred",
): string {
  if (err && typeof err === "object" && "message" in err) {
    return (err as { message: string }).message || fallback;
  }
  if (err instanceof Error) {
    return err.message || fallback;
  }
  return fallback;
}

export function getAudioUrl(path: string): string {
  if (path.startsWith("http")) {
    return path;
  }
  return `${API_BASE_URL}${path}`;
}
