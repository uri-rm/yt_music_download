import React, { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef } from 'react';
import { loadJSON, saveJSON } from '../storage/persist';
import { groupColors } from '../theme';
import { Group, Job, Persisted, Settings, Song } from '../types';

const KEY = 'ytapp:v1';

export const newId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 8);

interface State extends Persisted {
  hydrated: boolean;
}

type Action =
  | { type: 'hydrate'; data: Partial<Persisted> | null }
  | { type: 'settings'; patch: Partial<Settings> }
  | { type: 'job/upsert'; job: Job }
  | { type: 'job/patch'; id: string; patch: Partial<Job> }
  | { type: 'job/remove'; id: string }
  | { type: 'song/add'; song: Song }
  | { type: 'song/remove'; ids: string[] }
  | { type: 'group/add'; group: Group }
  | { type: 'group/update'; id: string; patch: Partial<Group> }
  | { type: 'group/remove'; id: string }
  | { type: 'group/assign'; songIds: string[]; groupId: string }
  | { type: 'group/unassign'; songIds: string[]; groupId: string };

const initial: State = {
  hydrated: false,
  settings: { serverUrl: '', apiKey: '', deviceId: `phone-${Math.random().toString(36).slice(2, 8)}` },
  songs: [],
  groups: [],
  jobs: [],
};

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case 'hydrate': {
      const d = action.data ?? {};
      return {
        ...state,
        hydrated: true,
        settings: { ...state.settings, ...(d.settings ?? {}) },
        songs: (d.songs ?? []).map((song) => ({
          ...song,
          ext: song.ext ?? 'mp4',
          hasCover: song.hasCover ?? false,
        })),
        groups: d.groups ?? [],
        jobs: d.jobs ?? [],
      };
    }
    case 'settings':
      return { ...state, settings: { ...state.settings, ...action.patch } };
    case 'job/upsert':
      return { ...state, jobs: [action.job, ...state.jobs.filter((j) => j.id !== action.job.id)].slice(0, 100) };
    case 'job/patch':
      return { ...state, jobs: state.jobs.map((j) => (j.id === action.id ? { ...j, ...action.patch } : j)) };
    case 'job/remove':
      return { ...state, jobs: state.jobs.filter((j) => j.id !== action.id) };
    case 'song/add':
      if (state.songs.some((s) => s.id === action.song.id)) {
        return {
          ...state,
          songs: state.songs.map((song) =>
            song.id === action.song.id
              ? {
                  ...action.song,
                  addedAt: song.addedAt,
                  groupIds: song.groupIds.length ? song.groupIds : action.song.groupIds,
                }
              : song,
          ),
        };
      }
      return { ...state, songs: [action.song, ...state.songs] };
    case 'song/remove':
      return { ...state, songs: state.songs.filter((s) => !action.ids.includes(s.id)) };
    case 'group/add':
      return { ...state, groups: [...state.groups, action.group] };
    case 'group/update':
      return { ...state, groups: state.groups.map((g) => (g.id === action.id ? { ...g, ...action.patch } : g)) };
    case 'group/remove':
      return {
        ...state,
        groups: state.groups.filter((g) => g.id !== action.id),
        songs: state.songs.map((s) => ({ ...s, groupIds: s.groupIds.filter((id) => id !== action.id) })),
        jobs: state.jobs.map((j) => (j.groupId === action.id ? { ...j, groupId: null } : j)),
      };
    case 'group/assign':
      return {
        ...state,
        songs: state.songs.map((s) =>
          action.songIds.includes(s.id) && !s.groupIds.includes(action.groupId)
            ? { ...s, groupIds: [...s.groupIds, action.groupId] }
            : s,
        ),
      };
    case 'group/unassign':
      return {
        ...state,
        songs: state.songs.map((s) =>
          action.songIds.includes(s.id) ? { ...s, groupIds: s.groupIds.filter((g) => g !== action.groupId) } : s,
        ),
      };
    default:
      return state;
  }
}

interface StoreValue {
  state: State;
  dispatch: React.Dispatch<Action>;
  /** Devuelve el grupo con ese nombre (sin distinguir mayúsculas) o lo crea. */
  ensureGroup: (name: string, color?: string) => Group;
}

const Ctx = createContext<StoreValue | null>(null);

export function StoreProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initial);
  const ref = useRef(state);
  ref.current = state;

  useEffect(() => {
    loadJSON<Persisted>(KEY).then((data) => dispatch({ type: 'hydrate', data }));
  }, []);

  useEffect(() => {
    if (!state.hydrated) return;
    const { hydrated, ...persisted } = state;
    saveJSON(KEY, persisted);
  }, [state]);

  const ensureGroup = useCallback((name: string, color?: string): Group => {
    const clean = name.trim();
    const existing = ref.current.groups.find((g) => g.name.toLowerCase() === clean.toLowerCase());
    if (existing) return existing;
    const group: Group = {
      id: newId(),
      name: clean,
      color: color ?? groupColors[ref.current.groups.length % groupColors.length],
      createdAt: Date.now(),
    };
    dispatch({ type: 'group/add', group });
    return group;
  }, []);

  const value = useMemo(() => ({ state, dispatch, ensureGroup }), [state, ensureGroup]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useStore(): StoreValue {
  const v = useContext(Ctx);
  if (!v) throw new Error('useStore fuera de StoreProvider');
  return v;
}
