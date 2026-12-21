import axios from 'axios';

export const API_BASE = '/api/v1';

export const http = axios.create({ baseURL: API_BASE, timeout: 30_000 });

/** A failed request: the server's sentence, and its code when it sent one. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    readonly code?: string
  ) {
    super(message);
  }
}

/** The API answers errors as `{detail, code}`; request validation as `{detail: [...]}`. */
export function errorMessage(data: unknown, fallback: string): string {
  const { detail } = (data ?? {}) as { detail?: unknown };
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((v: { msg?: string }) => v.msg).join('; ');
  return fallback;
}

http.interceptors.response.use(
  (response) => response,
  (error) =>
    Promise.reject(
      new ApiError(
        errorMessage(error.response?.data, error.message ?? 'Request failed'),
        error.response?.status,
        error.response?.data?.code
      )
    )
);

export function errorText(err: unknown): string {
  return err instanceof Error ? err.message : 'Request failed';
}

/** Drops unset filters, so they never travel as `?status=`. */
export function query(params: object): Record<string, string | number | boolean> {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== '')
  );
}
