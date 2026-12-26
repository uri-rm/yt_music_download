import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { ApiError, createApi } from '../api/client';
import { useStore } from '../state/store';
import { Job, RestoreState } from '../types';
import { ensureCoversDir, ensureSongsDir, coverUri, FileSystem, songUri } from './files';

interface SyncValue {
  syncing: boolean;
  lastSync: number | null;
  lastError: string | null;
  /** Señal "estoy listo": pide los pendientes al backend, los descarga y confirma. */
  syncNow: (silent?: boolean) => Promise<number>;
  /** Envía una URL de YouTube al backend. */
  sendUrl: (url: string, groupId: string | null) => Promise<void>;
  retryBackup: (jobId: string) => Promise<void>;
  restoreState: RestoreState | null;
  startRestore: () => Promise<RestoreState>;
  cancelRestore: () => Promise<RestoreState>;
}

const Ctx = createContext<SyncValue | null>(null);

const MAX_JOB_AGE = 48 * 3600 * 1000;

function isActive(job: Job): boolean {
  if (Date.now() - job.createdAt > MAX_JOB_AGE) return false;
  if (['PENDING', 'DOWNLOADING', 'PROCESSING'].includes(job.status)) return true;
  if (job.status === 'READY') {
    return job.delivery_status !== 'DELIVERED' || ['QUEUED', 'UPLOADING'].includes(job.backup_status);
  }
  return false;
}

export function SyncProvider({ children }: { children: React.ReactNode }) {
  const { state, dispatch } = useStore();
  const ref = useRef(state);
  ref.current = state;

  const [syncing, setSyncing] = useState(false);
  const [lastSync, setLastSync] = useState<number | null>(null);
  const [lastError, setLastError] = useState<string | null>(null);
  const [restoreState, setRestoreState] = useState<RestoreState | null>(null);
  const busy = useRef(false);

  const getApi = useCallback(() => createApi(ref.current.settings), []);

  const syncNow = useCallback(
    async (silent = false): Promise<number> => {
      if (busy.current || !ref.current.settings.serverUrl) return 0;
      busy.current = true;
      setSyncing(true);
      if (!silent) setLastError(null);
      let received = 0;
      try {
        const api = getApi();
        const res = await api.ready(20); // señal de reconexión
        await ensureSongsDir();
        await ensureCoversDir();
        for (const item of res.items) {
          try {
            const ext = item.file_ext === 'mp4' ? 'mp4' : 'mp3';
            const dest = songUri(item.download_id, ext);
            const info = await FileSystem.getInfoAsync(dest);
            if (!info.exists) {
              const tmp = `${dest}.part`;
              let lastError: any = null;
              for (let attempt = 0; attempt < 3; attempt++) {
                try {
                  const r = await FileSystem.downloadAsync(api.absolute(item.file_url), tmp, { headers: api.headers() });
                  if (r.status !== 200 && r.status !== 206) {
                    await FileSystem.deleteAsync(tmp, { idempotent: true });
                    throw new Error(`HTTP ${r.status}`);
                  }
                  await FileSystem.moveAsync({ from: tmp, to: dest });
                  break;
                } catch (e) {
                  lastError = e;
                  await FileSystem.deleteAsync(tmp, { idempotent: true });
                  if (attempt < 2) await new Promise((resolve) => setTimeout(resolve, 1000 * (attempt + 1)));
                }
              }
              if (!(await FileSystem.getInfoAsync(dest)).exists) {
                if (item.source === 'drive') {
                  try {
                    await api.nack(item.download_id, lastError?.message ?? 'Fallo al descargar');
                  } catch {
                    // Preserve the original download error for the caller.
                  }
                }
                throw lastError ?? new Error('No se pudo guardar el archivo');
              }
            }
            await api.ack(item.download_id); // ACK immediately after the audio is saved
            dispatch({ type: 'job/patch', id: item.download_id, patch: { delivery_status: 'DELIVERED' } });

            let hasCover = false;
            if (item.thumbnail_url) {
              try {
                const coverDest = coverUri(item.download_id);
                const coverInfo = await FileSystem.getInfoAsync(coverDest);
                if (!coverInfo.exists) {
                  const coverTmp = `${coverDest}.part`;
                  const coverRes = await FileSystem.downloadAsync(
                    api.absolute(item.thumbnail_url),
                    coverTmp,
                    { headers: api.headers() },
                  );
                  if (coverRes.status !== 200) {
                    await FileSystem.deleteAsync(coverTmp, { idempotent: true });
                    throw new Error(`HTTP ${coverRes.status}`);
                  }
                  await FileSystem.moveAsync({ from: coverTmp, to: coverDest });
                }
                hasCover = true;
              } catch (e) {
                hasCover = false;
              }
            }
            const job = ref.current.jobs.find((j) => j.id === item.download_id);
            dispatch({
              type: 'song/add',
              song: {
                id: item.download_id,
                title: item.title ?? job?.title ?? 'Sin título',
                size: item.file_size ?? 0,
                addedAt: Date.now(),
                groupIds: job?.groupId ? [job.groupId] : [],
                sourceUrl: job?.url,
                ext,
                hasCover,
              },
            });
            received++;
          } catch (e: any) {
            // Sin ack, el siguiente "ready" lo vuelve a entregar.
            setLastError(`No se pudo recibir "${item.title ?? item.download_id}": ${e?.message ?? e}`);
          }
        }
        setLastSync(Date.now());
      } catch (e: any) {
        if (!silent) setLastError(e?.message ?? 'Error de sincronización');
      } finally {
        busy.current = false;
        setSyncing(false);
      }
      return received;
    },
    [dispatch, getApi],
  );

  const sendUrl = useCallback(
    async (url: string, groupId: string | null) => {
      const d = await getApi().createDownload(url.trim());
      dispatch({
        type: 'job/upsert',
        job: {
          id: d.id,
          url: d.url,
          groupId,
          status: d.status,
          title: d.title ?? undefined,
          delivery_status: d.delivery_status,
          backup_status: d.backup_status,
          createdAt: Date.now(),
        },
      });
    },
    [dispatch, getApi],
  );

  const retryBackup = useCallback(
    async (jobId: string) => {
      const d = await getApi().retryBackup(jobId);
      dispatch({ type: 'job/patch', id: jobId, patch: { backup_status: d.backup_status, backupError: undefined } });
    },
    [dispatch, getApi],
  );

  const startRestore = useCallback(async (): Promise<RestoreState> => {
    const api = getApi();
    const state = await api.startRestore(
      ref.current.settings.deviceId,
      ref.current.songs.map((song) => song.id),
    );
    setRestoreState(state);
    return state;
  }, [getApi]);

  const cancelRestore = useCallback(async (): Promise<RestoreState> => {
    const api = getApi();
    const state = await api.cancelRestore(ref.current.settings.deviceId);
    setRestoreState(state);
    return state;
  }, [getApi]);

  const configured = !!state.settings.serverUrl;

  // Al abrir la app / volver a primer plano: sincroniza pendientes.
  useEffect(() => {
    if (!state.hydrated || !configured) return;
    syncNow(true);
    const sub = AppState.addEventListener('change', (s) => {
      if (s === 'active') syncNow(true);
    });
    return () => sub.remove();
  }, [state.hydrated, configured, state.settings.serverUrl, state.settings.deviceId, syncNow]);

  // Sondeo del estado de los envíos activos; cuando uno queda listo, lo recibe.
  useEffect(() => {
    if (!state.hydrated || !configured) return;
    let running = false;
    const tick = async () => {
      if (running) return;
      running = true;
      try {
        const active = ref.current.jobs.filter(isActive);
        if (!active.length) return;
        const api = getApi();
        let needSync = false;
        for (const job of active) {
          try {
            const d = await api.getDownload(job.id);
            dispatch({
              type: 'job/patch',
              id: job.id,
              patch: {
                status: d.status,
                title: d.title ?? job.title,
                delivery_status: d.delivery_status,
                backup_status: d.backup_status,
                error: d.error ?? undefined,
                backupError: d.backup_error ?? undefined,
              },
            });
            if (d.status === 'READY' && d.delivery_status === 'PENDING') needSync = true;
          } catch (e) {
            if (e instanceof ApiError && e.status === 404) {
              dispatch({ type: 'job/patch', id: job.id, patch: { status: 'FAILED', error: 'No existe en el servidor' } });
            }
          }
        }
        if (needSync) await syncNow(true);
      } finally {
        running = false;
      }
    };
    const timer = setInterval(tick, 3000);
    tick();
    return () => clearInterval(timer);
  }, [state.hydrated, configured, state.settings.serverUrl, getApi, dispatch, syncNow]);

  useEffect(() => {
    if (!state.hydrated || !configured) return;
    const poll = async () => {
      try {
        const api = getApi();
        const restore = await api.getRestore(state.settings.deviceId);
        setRestoreState(restore);
        if (restore.state === 'active') {
          await syncNow(true);
        }
      } catch {
        // Restore state is optional; normal sync remains available.
      }
    };
    poll();
    const timer = setInterval(poll, 3000);
    return () => clearInterval(timer);
  }, [state.hydrated, configured, state.settings.serverUrl, state.settings.deviceId, getApi, syncNow]);

  const value = useMemo(
    () => ({
      syncing,
      lastSync,
      lastError,
      restoreState,
      syncNow,
      sendUrl,
      retryBackup,
      startRestore,
      cancelRestore,
    }),
    [syncing, lastSync, lastError, restoreState, syncNow, sendUrl, retryBackup, startRestore, cancelRestore],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSync(): SyncValue {
  const v = useContext(Ctx);
  if (!v) throw new Error('useSync fuera de SyncProvider');
  return v;
}
