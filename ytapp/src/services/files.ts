// En SDK 54+ la API clásica (downloadAsync, etc.) vive en 'expo-file-system/legacy'.
import * as FileSystem from 'expo-file-system/legacy';

// Se guarda solo el id: la ruta absoluta puede cambiar entre actualizaciones en iOS.
export const songsDir = () => `${FileSystem.documentDirectory}songs/`;
export const coversDir = () => `${FileSystem.documentDirectory}covers/`;
export const songUri = (songOrId: { id: string; ext: 'mp3' | 'mp4' } | string, ext?: 'mp3' | 'mp4') =>
  typeof songOrId === 'string'
    ? `${songsDir()}${songOrId}.${ext ?? 'mp3'}`
    : `${songsDir()}${songOrId.id}.${songOrId.ext}`;
export const coverUri = (id: string) => `${coversDir()}${id}.jpg`;

export async function ensureSongsDir(): Promise<void> {
  const info = await FileSystem.getInfoAsync(songsDir());
  if (!info.exists) await FileSystem.makeDirectoryAsync(songsDir(), { intermediates: true });
}

export async function ensureCoversDir(): Promise<void> {
  const info = await FileSystem.getInfoAsync(coversDir());
  if (!info.exists) await FileSystem.makeDirectoryAsync(coversDir(), { intermediates: true });
}

export async function deleteSongFile(id: string): Promise<void> {
  await Promise.all([
    FileSystem.deleteAsync(`${songsDir()}${id}.mp3`, { idempotent: true }),
    FileSystem.deleteAsync(`${songsDir()}${id}.mp4`, { idempotent: true }),
    FileSystem.deleteAsync(coverUri(id), { idempotent: true }),
  ]);
}

export { FileSystem };
