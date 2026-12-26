export type DownloadStatus = 'PENDING' | 'DOWNLOADING' | 'PROCESSING' | 'READY' | 'FAILED';
export type DeliveryStatus = 'NOT_READY' | 'PENDING' | 'DELIVERED';
export type BackupStatus = 'DISABLED' | 'NOT_QUEUED' | 'QUEUED' | 'UPLOADING' | 'UPLOADED' | 'FAILED';

/** Respuesta del backend (DownloadOut) */
export interface ServerDownload {
  id: string;
  url: string;
  device_id: string;
  status: DownloadStatus;
  title: string | null;
  file_size: number | null;
  error: string | null;
  delivery_status: DeliveryStatus;
  delivered_at: string | null;
  backup_status: BackupStatus;
  backup_attempts: number;
  drive_file_id: string | null;
  backup_error: string | null;
  file_url: string | null;
  thumbnail_url: string | null;
}

export interface PendingItem {
  download_id: string;
  title: string | null;
  file_size: number | null;
  file_url: string;
  thumbnail_url: string | null;
  file_ext: string;
  source: 'local' | 'drive';
  size: number | null;
  created_at: string;
}

export interface RestoreState {
  state: 'idle' | 'active' | 'done' | 'cancelled';
  total: number;
  total_bytes: number;
  queued: number;
  in_flight: number;
  delivered: number;
  failed: number;
  skipped: number;
}

export interface ReadyResponse {
  device_id: string;
  count: number;
  items: PendingItem[];
}

export interface Settings {
  serverUrl: string;
  apiKey: string;
  deviceId: string;
}

export interface Song {
  id: string; // = id de la descarga en el backend
  title: string;
  size: number;
  addedAt: number;
  groupIds: string[];
  sourceUrl?: string;
  ext: 'mp3' | 'mp4';
  hasCover: boolean;
}

export interface Group {
  id: string;
  name: string;
  color: string;
  createdAt: number;
}

/** Envío local de una URL, con el grupo elegido de antemano */
export interface Job {
  id: string;
  url: string;
  groupId: string | null;
  status: DownloadStatus;
  title?: string;
  delivery_status: DeliveryStatus;
  backup_status: BackupStatus;
  error?: string;
  backupError?: string;
  createdAt: number;
}

export interface Persisted {
  settings: Settings;
  songs: Song[];
  groups: Group[];
  jobs: Job[];
}
