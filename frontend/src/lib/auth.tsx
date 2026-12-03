import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from './api';

export interface User {
  id: number;
  name: string;
  email: string;
  role: 'customer' | 'vendor';
  household_id: number | null;
  household_name: string | null;
  preferences: Record<string, any>;
}

type Account = { user: User };
interface AuthContext {
  user: User | null;
  busy: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string, role: User['role']) => Promise<void>;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
}
const Context = createContext<AuthContext | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [busy, setBusy] = useState(true);
  const refresh = useCallback(async () => {
    try {
      setUser(await api<User>('/users/me'));
    } catch {
      setUser(null);
    } finally {
      setBusy(false);
    }
  }, []);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  useEffect(() => {
    const expire = () => {
      setUser(null);
      queryClient.clear();
    };
    window.addEventListener('fridgemind:unauthorized', expire);
    return () => window.removeEventListener('fridgemind:unauthorized', expire);
  }, [queryClient]);
  async function authenticate(route: string, body: object) {
    const response = await api<Account>(`/auth/${route}`, { method: 'POST', body });
    queryClient.clear();
    setUser(response.user);
  }
  const value: AuthContext = {
    user,
    busy,
    refresh,
    login: (email, password) => authenticate('login', { email, password }),
    register: (name, email, password, role) => authenticate('register', { name, email, password, role }),
    logout: async () => {
      await api('/auth/logout', { method: 'POST' });
      queryClient.clear();
      setUser(null);
    },
  };
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAuth() {
  const value = useContext(Context);
  if (!value) throw new Error('Authentication provider is unavailable.');
  return value;
}
