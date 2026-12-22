import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import {
  authApi,
  clearSession,
  getCachedUser,
  getStoredTokens,
  storeSession,
} from "../api/client";
import type { TokenResponse, User, UserRole } from "../types/auth";

interface AuthContextValue {
  user: User | null;
  isLoading: boolean;
  loginWithTokens: (data: TokenResponse) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function getHomeRouteForRole(role: UserRole): string {
  switch (role) {
    case "ADMIN":
      return "/admin";
    case "PROFESSOR":
      return "/professor";
    case "STUDENT":
      return "/estudante";
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => getCachedUser());
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(getStoredTokens().accessToken));

  useEffect(() => {
    const { accessToken } = getStoredTokens();
    if (!accessToken) {
      setIsLoading(false);
      return;
    }

    authApi
      .me()
      .then((freshUser) => {
        setUser(freshUser);
        localStorage.setItem("osce_cached_user", JSON.stringify(freshUser));
      })
      .catch(() => {
        // Se estiver offline, mantem usuario em cache; se token invalido, limpa sessao
        if (navigator.onLine) {
          clearSession();
          setUser(null);
        }
      })
      .finally(() => setIsLoading(false));
  }, []);

  const loginWithTokens = (data: TokenResponse) => {
    storeSession(data);
    setUser(data.user);
  };

  const logout = () => {
    clearSession();
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, isLoading, loginWithTokens, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth deve ser utilizado dentro de AuthProvider.");
  }
  return ctx;
}
