import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  fetchCurrentUser,
  fetchProfile,
  fetchResumes,
  getStoredToken,
  loginUser,
  registerUser,
  setStoredToken,
  setUnauthorizedListener,
} from '../services/api';
import type { Profile, Resume, User } from '../types/api';

interface AuthContextValue {
  user: User | null;
  profile: Profile | null;
  resumes: Resume[];
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
  refreshProfile: () => Promise<Profile | null>;
  refreshResumes: () => Promise<Resume[]>;
  setProfile: React.Dispatch<React.SetStateAction<Profile | null>>;
  setResumes: React.Dispatch<React.SetStateAction<Resume[]>>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const clearSession = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setProfile(null);
    setResumes([]);
  }, []);

  const hydrateUserData = useCallback(async () => {
    const [prof, resList] = await Promise.all([
      fetchProfile().catch(() => null),
      fetchResumes().catch(() => []),
    ]);
    setProfile(prof);
    setResumes(resList);
  }, []);

  useEffect(() => {
    setUnauthorizedListener(() => {
      clearSession();
    });
    return () => setUnauthorizedListener(null);
  }, [clearSession]);

  useEffect(() => {
    let active = true;
    async function bootstrap() {
      const token = getStoredToken();
      if (!token) {
        if (active) setIsLoading(false);
        return;
      }
      try {
        const me = await fetchCurrentUser();
        if (!active) return;
        setUser(me);
        await hydrateUserData();
      } catch {
        if (active) clearSession();
      } finally {
        if (active) setIsLoading(false);
      }
    }
    bootstrap();
    return () => {
      active = false;
    };
  }, [clearSession, hydrateUserData]);

  const login = useCallback(
    async (email: string, password: string) => {
      const data = await loginUser({ email, password });
      setStoredToken(data.access_token);
      setUser(data.user);
      await hydrateUserData();
    },
    [hydrateUserData],
  );

  const register = useCallback(async (name: string, email: string, password: string) => {
    const data = await registerUser({ name, email, password });
    setStoredToken(data.access_token);
    setUser(data.user);
    setProfile(null);
    setResumes([]);
  }, []);

  const logout = useCallback(() => {
    clearSession();
  }, [clearSession]);

  const refreshProfile = useCallback(async () => {
    const prof = await fetchProfile();
    setProfile(prof);
    return prof;
  }, []);

  const refreshResumes = useCallback(async () => {
    const resList = await fetchResumes();
    setResumes(resList);
    return resList;
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        profile,
        resumes,
        isAuthenticated: Boolean(user),
        isLoading,
        login,
        register,
        logout,
        refreshProfile,
        refreshResumes,
        setProfile,
        setResumes,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
