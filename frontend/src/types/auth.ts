export type UserRole = "ADMIN" | "PROFESSOR" | "STUDENT";

export interface User {
  id: number;
  name: string;
  email: string;
  registration_number: string | null;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  user: User;
}

export interface RequestCodeResponse {
  message: string;
  expires_in_minutes: number;
}
