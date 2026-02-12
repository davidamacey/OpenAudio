import { get, post } from "./client";
import axios from "axios";

const AUTH_BASE_URL =
  typeof window !== "undefined"
    ? import.meta.env.VITE_API_URL || "/api/v1"
    : "/api/v1";

export interface UserResponse {
  id: string;
  email: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string | null;
  token_type: string;
  expires_in: number;
}

export interface PasswordPolicyResponse {
  min_length: number;
  require_uppercase: boolean;
  require_lowercase: boolean;
  require_digit: boolean;
  require_special: boolean;
}

export async function login(
  email: string,
  password: string,
): Promise<TokenResponse> {
  // OAuth2PasswordRequestForm expects form-urlencoded
  const params = new URLSearchParams();
  params.append("username", email);
  params.append("password", password);

  // Use axios directly for form-urlencoded
  const response = await axios.post<TokenResponse>(
    `${AUTH_BASE_URL}/auth/login`,
    params,
    {
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
    },
  );
  return response.data;
}

export async function register(
  email: string,
  password: string,
  fullName?: string,
): Promise<UserResponse> {
  return post<UserResponse>("/auth/register", {
    email,
    password,
    full_name: fullName,
  });
}

export async function refreshTokens(
  refreshToken: string,
): Promise<TokenResponse> {
  // Use raw axios to bypass interceptors (avoid infinite loop)
  const response = await axios.post<TokenResponse>(
    `${AUTH_BASE_URL}/auth/refresh`,
    { refresh_token: refreshToken },
  );
  return response.data;
}

export async function logout(): Promise<void> {
  try {
    await post<{ message: string }>("/auth/logout", {});
  } catch {
    // Swallow errors - we're logging out regardless
  }
}

export async function getMe(): Promise<UserResponse> {
  return get<UserResponse>("/auth/me");
}

export async function getPasswordPolicy(): Promise<PasswordPolicyResponse> {
  return get<PasswordPolicyResponse>("/auth/password-policy");
}

export interface AuthStatusResponse {
  enabled: boolean;
}

export async function getAuthStatus(): Promise<AuthStatusResponse> {
  return get<AuthStatusResponse>("/auth/status");
}
