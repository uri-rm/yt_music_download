import { ReadyResponse, RestoreState, ServerDownload, Settings } from '../types';

export class ApiError extends Error {
  status?: number;
  constructor(message: string, status?: number) {
    super(message);
    this.status = status;
  }
}

export function createApi(settings: Settings) {
  const base = settings.serverUrl.trim().replace(/\/+$/, '');

  const headers = (): Record<string, string> => (settings.apiKey ? { 'X-API-Key': settings.apiKey } : {});

  async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 15000): Promise<T> {
    if (!base) throw new ApiError('Configura la URL del servidor en Ajustes');
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(base + path, {
        ...init,
        signal: ctrl.signal,
        headers: { 'Content-Type': 'application/json', ...headers(), ...(init.headers as object) },
      });
      if (!res.ok) {
        let detail = `Error ${res.status}`;
        try {
          const body = await res.json();
          if (typeof body.detail === 'string') detail = body.detail;
          else if (Array.isArray(body.detail)) detail = body.detail.map((d: any) => d.msg).join('; ');
        } catch {
          /* sin cuerpo JSON */
        }
        throw new ApiError(detail, res.status);
      }
      return (await res.json()) as T;
    } catch (e: any) {
      if (e instanceof ApiError) throw e;
      if (e?.name === 'AbortError') throw new ApiError('Tiempo de espera agotado');
      throw new ApiError('No se pudo conectar al servidor (¿misma red Wi‑Fi?)');
    } finally {
      clearTimeout(timer);
    }
  }

  return {
    base,
    headers,
    absolute: (path: string) => base + path,
    health: () => request<{ status: string }>('/health', {}, 6000),
    createDownload: (url: string) =>
      request<ServerDownload>('/api/v1/downloads', {
        method: 'POST',
        body: JSON.stringify({ url, device_id: settings.deviceId }),
      }),
    getDownload: (id: string) => request<ServerDownload>(`/api/v1/downloads/${id}`),
    ready: (limit = 20) =>
      request<ReadyResponse>(`/api/v1/devices/${encodeURIComponent(settings.deviceId)}/ready`, {
        method: 'POST',
        body: JSON.stringify({ limit }),
      }),
    ack: (id: string) => request<ServerDownload>(`/api/v1/downloads/${id}/ack`, { method: 'POST' }),
    retryBackup: (id: string) =>
      request<ServerDownload>(`/api/v1/downloads/${id}/backup/retry`, { method: 'POST' }),
    startRestore: (deviceId: string, haveIds: string[]) =>
      request<RestoreState>(`/api/v1/devices/${encodeURIComponent(deviceId)}/restore`, {
        method: 'POST',
        body: JSON.stringify({ have_ids: haveIds }),
      }),
    getRestore: (deviceId: string) =>
      request<RestoreState>(`/api/v1/devices/${encodeURIComponent(deviceId)}/restore`),
    cancelRestore: (deviceId: string) =>
      request<RestoreState>(`/api/v1/devices/${encodeURIComponent(deviceId)}/restore`, {
        method: 'DELETE',
      }),
    nack: (id: string, reason: string) =>
      request<ServerDownload>(`/api/v1/downloads/${id}/nack`, {
        method: 'POST',
        body: JSON.stringify({ reason }),
      }),
  };
}

export type Api = ReturnType<typeof createApi>;
