"use client";

import { useLocalStorageState } from "ahooks";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import { DEFAULT_HOST_ID, type HostId, isHostId } from "@/config/hosts";
import type { PluginCardData } from "@/components/plugin-card";
import {
  DEFAULT_WORKBENCH_AGENT,
  isWorkbenchAgentId,
  type WorkbenchAgentId,
} from "@/lib/skill-install";
import type { CatalogLayout, SkillListItem } from "@/lib/skills";

export interface PeekState {
  slug: string;
  list: string[];
}

export interface CatalogWorkbenchValue {
  skills: readonly SkillListItem[];
  layout: CatalogLayout;
  plugins: readonly PluginCardData[];
  host: HostId;
  setHost: (host: HostId) => void;
  agent: WorkbenchAgentId;
  setAgent: (agent: WorkbenchAgentId) => void;
  safetyHooksMode: boolean;
  setSafetyHooksMode: (value: boolean) => void;
  globalInstall: boolean;
  setGlobalInstall: (value: boolean) => void;
  selectedSlugs: string[];
  setSelectedSlugs: (slugs: readonly string[]) => void;
  isSelected: (slug: string) => boolean;
  toggleSkill: (slug: string) => void;
  addSkill: (slug: string) => void;
  removeSkill: (slug: string) => void;
  clearSkills: () => void;
  paletteOpen: boolean;
  openPalette: () => void;
  closePalette: () => void;
  setPaletteOpen: (open: boolean) => void;
  trayExpanded: boolean;
  setTrayExpanded: (expanded: boolean) => void;
  toggleTrayExpanded: () => void;
  peekState: PeekState | null;
  openPeek: (slug: string, list?: readonly string[]) => void;
  closePeek: () => void;
  stepPeek: (delta: -1 | 1) => void;
}

const noopSubscribe = () => () => {};
const EMPTY_LAYOUT: CatalogLayout = { groups: [], featured: [] };

const FALLBACK_WORKBENCH: CatalogWorkbenchValue = {
  skills: [],
  layout: EMPTY_LAYOUT,
  plugins: [],
  host: DEFAULT_HOST_ID,
  setHost: () => {},
  agent: DEFAULT_WORKBENCH_AGENT,
  setAgent: () => {},
  safetyHooksMode: false,
  setSafetyHooksMode: () => {},
  globalInstall: false,
  setGlobalInstall: () => {},
  selectedSlugs: [],
  setSelectedSlugs: () => {},
  isSelected: () => false,
  toggleSkill: () => {},
  addSkill: () => {},
  removeSkill: () => {},
  clearSkills: () => {},
  paletteOpen: false,
  openPalette: () => {},
  closePalette: () => {},
  setPaletteOpen: () => {},
  trayExpanded: false,
  setTrayExpanded: () => {},
  toggleTrayExpanded: () => {},
  peekState: null,
  openPeek: () => {},
  closePeek: () => {},
  stepPeek: () => {},
};

const CatalogWorkbenchContext =
  createContext<CatalogWorkbenchValue>(FALLBACK_WORKBENCH);

interface CatalogWorkbenchProviderProps {
  skills: SkillListItem[];
  layout: CatalogLayout;
  plugins: PluginCardData[];
  children: ReactNode;
}

export function CatalogWorkbenchProvider({
  skills,
  layout,
  plugins,
  children,
}: CatalogWorkbenchProviderProps) {
  const hydrated = useSyncExternalStore(
    noopSubscribe,
    () => true,
    () => false,
  );

  const [storedHost, setStoredHost] = useLocalStorageState<HostId>(
    "nika-skills:host",
    { defaultValue: DEFAULT_HOST_ID },
  );
  const [storedAgent, setStoredAgent] = useLocalStorageState<WorkbenchAgentId>(
    "adonis-skills:agent",
    { defaultValue: DEFAULT_WORKBENCH_AGENT },
  );
  const [storedGlobal, setStoredGlobal] = useLocalStorageState<boolean>(
    "nika-skills:global-flag",
    { defaultValue: false },
  );
  const [storedSlugs, setStoredSlugs] = useLocalStorageState<string[]>(
    "nika-skills:selected-skills",
    { defaultValue: [] },
  );

  const [paletteOpen, setPaletteOpen] = useState(false);
  const [trayExpandedState, setTrayExpanded] = useState(false);
  const [peekState, setPeekState] = useState<PeekState | null>(null);
  const [safetyHooksMode, setSafetyHooksMode] = useState(false);

  const validSlugs = useMemo(
    () => new Set(skills.map((skill) => skill.slug)),
    [skills],
  );
  const defaultPeekList = useMemo(
    () => skills.map((skill) => skill.slug),
    [skills],
  );

  const host: HostId =
    hydrated && isHostId(storedHost) ? storedHost : DEFAULT_HOST_ID;
  const agent: WorkbenchAgentId =
    hydrated && isWorkbenchAgentId(storedAgent)
      ? storedAgent
      : DEFAULT_WORKBENCH_AGENT;
  const globalInstall = hydrated ? Boolean(storedGlobal) : false;

  const selectedSlugs = useMemo(() => {
    if (!hydrated || !Array.isArray(storedSlugs)) return [];
    const seen = new Set<string>();
    const filtered: string[] = [];
    for (const slug of storedSlugs) {
      if (typeof slug !== "string" || !validSlugs.has(slug) || seen.has(slug))
        continue;
      seen.add(slug);
      filtered.push(slug);
    }
    return filtered;
  }, [hydrated, storedSlugs, validSlugs]);

  const selectedSet = useMemo(() => new Set(selectedSlugs), [selectedSlugs]);
  // Track the latest pending list synchronously so back-to-back toggles in one
  // render tick do not overwrite each other inside ahooks' useLocalStorageState.
  const pendingSlugsRef = useRef<string[]>(selectedSlugs);
  useEffect(() => {
    pendingSlugsRef.current = selectedSlugs;
  }, [selectedSlugs]);

  const setHost = useCallback(
    (next: HostId) => setStoredHost(next),
    [setStoredHost],
  );
  const setAgent = useCallback(
    (next: WorkbenchAgentId) => {
      setStoredAgent(next);
      setStoredHost("skills-cli");
    },
    [setStoredAgent, setStoredHost],
  );
  const setGlobalInstall = useCallback(
    (next: boolean) => setStoredGlobal(next),
    [setStoredGlobal],
  );

  const isSelected = useCallback(
    (slug: string) => selectedSet.has(slug),
    [selectedSet],
  );

  const commitSlugs = useCallback(
    (updater: (current: string[]) => string[]) => {
      const base = pendingSlugsRef.current.filter((item) =>
        validSlugs.has(item),
      );
      const next = updater(base);
      pendingSlugsRef.current = next;
      setStoredSlugs(next);
    },
    [setStoredSlugs, validSlugs],
  );

  const setSelectedSlugs = useCallback(
    (slugs: readonly string[]) => {
      const seen = new Set<string>();
      const unique: string[] = [];
      for (const slug of slugs) {
        if (!validSlugs.has(slug) || seen.has(slug)) continue;
        seen.add(slug);
        unique.push(slug);
      }
      pendingSlugsRef.current = unique;
      setStoredSlugs(unique);
    },
    [setStoredSlugs, validSlugs],
  );

  const toggleSkill = useCallback(
    (slug: string) => {
      if (!validSlugs.has(slug)) return;
      setSafetyHooksMode(false);
      commitSlugs((list) =>
        list.includes(slug)
          ? list.filter((item) => item !== slug)
          : [...list, slug],
      );
    },
    [commitSlugs, validSlugs],
  );

  const addSkill = useCallback(
    (slug: string) => {
      if (!validSlugs.has(slug)) return;
      setSafetyHooksMode(false);
      commitSlugs((list) => (list.includes(slug) ? list : [...list, slug]));
    },
    [commitSlugs, validSlugs],
  );

  const removeSkill = useCallback(
    (slug: string) => {
      setSafetyHooksMode(false);
      commitSlugs((list) => list.filter((item) => item !== slug));
    },
    [commitSlugs],
  );

  const clearSkills = useCallback(() => {
    setSafetyHooksMode(false);
    setTrayExpanded(false);
    commitSlugs(() => []);
  }, [commitSlugs]);

  const trayExpanded = selectedSlugs.length > 0 && trayExpandedState;
  const toggleTrayExpanded = useCallback(() => {
    setTrayExpanded((prev) => !prev);
  }, []);

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  const openPeek = useCallback(
    (slug: string, list?: readonly string[]) => {
      if (!validSlugs.has(slug)) return;
      const resolvedList =
        list && list.length > 0 && list.includes(slug)
          ? [...list]
          : defaultPeekList;
      setPeekState({ slug, list: resolvedList });
    },
    [defaultPeekList, validSlugs],
  );

  const closePeek = useCallback(() => setPeekState(null), []);

  const stepPeek = useCallback((delta: -1 | 1) => {
    setPeekState((current) => {
      if (!current || current.list.length <= 1) return current;
      const index = current.list.indexOf(current.slug);
      if (index === -1) return current;
      const nextIndex = index + delta;
      if (nextIndex < 0 || nextIndex >= current.list.length) return current;
      return { ...current, slug: current.list[nextIndex] };
    });
  }, []);

  const value = useMemo<CatalogWorkbenchValue>(
    () => ({
      skills,
      layout,
      plugins,
      host,
      setHost,
      agent,
      setAgent,
      safetyHooksMode,
      setSafetyHooksMode,
      globalInstall,
      setGlobalInstall,
      selectedSlugs,
      setSelectedSlugs,
      isSelected,
      toggleSkill,
      addSkill,
      removeSkill,
      clearSkills,
      paletteOpen,
      openPalette,
      closePalette,
      setPaletteOpen,
      trayExpanded,
      setTrayExpanded,
      toggleTrayExpanded,
      peekState,
      openPeek,
      closePeek,
      stepPeek,
    }),
    [
      skills,
      layout,
      plugins,
      host,
      setHost,
      agent,
      setAgent,
      safetyHooksMode,
      globalInstall,
      setGlobalInstall,
      selectedSlugs,
      setSelectedSlugs,
      isSelected,
      toggleSkill,
      addSkill,
      removeSkill,
      clearSkills,
      paletteOpen,
      openPalette,
      closePalette,
      trayExpanded,
      toggleTrayExpanded,
      peekState,
      openPeek,
      closePeek,
      stepPeek,
    ],
  );

  return (
    <CatalogWorkbenchContext.Provider value={value}>
      {children}
    </CatalogWorkbenchContext.Provider>
  );
}

export function useCatalogWorkbench(): CatalogWorkbenchValue {
  return useContext(CatalogWorkbenchContext);
}
