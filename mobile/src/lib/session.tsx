// Session: auth token, account, profiles and the active profile, shared by every screen.

import AsyncStorage from "@react-native-async-storage/async-storage";
import * as SecureStore from "expo-secure-store";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react";
import { Platform } from "react-native";

import { api, setToken } from "./api";
import type { Account, Language, Profile } from "./types";

const TOKEN_KEY = "babylanguage.token";
const PROFILE_KEY = "babylanguage.profile";

// expo-secure-store does not exist on web (used only to preview the app in a browser).
const tokenStore = {
  get: () =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.getItem(TOKEN_KEY) ?? null)
      : SecureStore.getItemAsync(TOKEN_KEY),
  set: (value: string) =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.setItem(TOKEN_KEY, value))
      : SecureStore.setItemAsync(TOKEN_KEY, value),
  clear: () =>
    Platform.OS === "web"
      ? Promise.resolve(globalThis.localStorage?.removeItem(TOKEN_KEY))
      : SecureStore.deleteItemAsync(TOKEN_KEY),
};

interface Session {
  ready: boolean;
  signedIn: boolean;
  account: Account | null;
  profiles: Profile[];
  profile: Profile | null;
  languages: Record<string, Language>;
  signIn: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  selectProfile: (id: number) => Promise<void>;
  refresh: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [account, setAccount] = useState<Account | null>(null);
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [profileId, setProfileId] = useState<number | null>(null);
  const [languages, setLanguages] = useState<Record<string, Language>>({});

  const load = useCallback(async () => {
    const [me, list, langs, saved] = await Promise.all([
      api<Account>("/auth/me"),
      api<Profile[]>("/profiles"),
      api<Language[]>("/languages"),
      AsyncStorage.getItem(PROFILE_KEY),
    ]);
    setAccount(me);
    setProfiles(list);
    setLanguages(Object.fromEntries(langs.map((l) => [l.code, l])));
    const wanted = list.find((p) => String(p.id) === saved) ?? list[0];
    setProfileId(wanted?.id ?? null);
  }, []);

  const start = useCallback(
    async (token: string) => {
      setToken(token);
      await load();
      setSignedIn(true);
    },
    [load],
  );

  useEffect(() => {
    (async () => {
      const token = await tokenStore.get();
      if (token) {
        try {
          await start(token);
        } catch {
          setToken(null); // expired token or server unreachable: back to the login screen
        }
      }
      setReady(true);
    })();
  }, [start]);

  const signIn = async (email: string, password: string) => {
    const { access_token } = await api<{ access_token: string }>("/auth/login", {
      body: { email, password },
    });
    await tokenStore.set(access_token);
    await start(access_token);
  };

  const register = async (name: string, email: string, password: string) => {
    const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Paris";
    const { access_token } = await api<{ access_token: string }>("/auth/register", {
      body: { email, password, display_name: name, timezone },
    });
    await tokenStore.set(access_token);
    await start(access_token);
  };

  const signOut = async () => {
    await tokenStore.clear();
    setToken(null);
    setSignedIn(false);
    setAccount(null);
    setProfiles([]);
    setProfileId(null);
  };

  const selectProfile = async (id: number) => {
    setProfileId(id);
    await AsyncStorage.setItem(PROFILE_KEY, String(id));
  };

  const value: Session = {
    ready,
    signedIn,
    account,
    profiles,
    profile: profiles.find((p) => p.id === profileId) ?? null,
    languages,
    signIn,
    register,
    signOut,
    selectProfile,
    refresh: load,
  };
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession must be used inside SessionProvider");
  return session;
}
