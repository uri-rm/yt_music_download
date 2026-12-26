import { setAudioModeAsync, useAudioPlayer, useAudioPlayerStatus } from 'expo-audio';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { PermissionsAndroid, Platform } from 'react-native';
import { Song } from '../types';
import { useStore } from '../state/store';
import { coverUri, songUri } from './files';
import { navigationRef } from '../navigation/navigationRef';

interface PlayerValue {
  current: Song | null;
  playing: boolean;
  position: number;
  duration: number;
  play: (song: Song, queue?: Song[]) => void;
  toggle: () => void;
  next: () => void;
  prev: () => void;
  stop: () => void;
  seekTo: (seconds: number) => void;
}

const Ctx = createContext<PlayerValue | null>(null);

export function PlayerProvider({ children }: { children: React.ReactNode }) {
  const player = useAudioPlayer(null);
  const status = useAudioPlayerStatus(player);
  const { state } = useStore();
  const stateRef = useRef(state);
  stateRef.current = state;
  const [queue, setQueue] = useState<Song[]>([]);
  const [index, setIndex] = useState(-1);
  const current = index >= 0 ? queue[index] ?? null : null;
  const finishedRef = useRef(false);
  const lockScreenActiveRef = useRef(false);

  useEffect(() => {
    setAudioModeAsync({
      shouldPlayInBackground: true,
      interruptionMode: 'doNotMix',
      interruptionModeAndroid: 'doNotMix',
    }).catch(() => {});
  }, []);

  const requestNotificationPermission = useCallback(async () => {
    if (Platform.OS !== 'android' || Platform.Version < 33) return;
    try {
      await PermissionsAndroid.request(PermissionsAndroid.PERMISSIONS.POST_NOTIFICATIONS);
    } catch {
      // The audio and foreground service continue without notification permission.
    }
  }, []);

  const lockMetadata = useCallback((song: Song) => {
    const groupNames = stateRef.current.groups
      .filter((group) => song.groupIds.includes(group.id))
      .map((group) => group.name);
    return {
      title: song.title,
      artist: groupNames.length ? groupNames.join(', ') : 'YT Local',
      artworkUrl: song.hasCover ? coverUri(song.id) : undefined,
    };
  }, []);

  const activateLockScreen = useCallback(
    (song: Song) => {
      const metadata = lockMetadata(song);
      if (lockScreenActiveRef.current) {
        player.updateLockScreenMetadata(metadata);
      } else {
        player.setActiveForLockScreen(true, metadata, {
          showSeekForward: false,
          showSeekBackward: false,
        });
        lockScreenActiveRef.current = true;
      }
    },
    [lockMetadata, player],
  );

  const load = useCallback(
    (song: Song) => {
      player.replace({ uri: songUri(song) });
      activateLockScreen(song);
      void requestNotificationPermission();
      player.play();
    },
    [activateLockScreen, player, requestNotificationPermission],
  );

  const play = useCallback(
    (song: Song, q?: Song[]) => {
      const list = q && q.length ? q : [song];
      setQueue(list);
      setIndex(Math.max(0, list.findIndex((s) => s.id === song.id)));
      load(song);
      navigationRef.current?.navigate('Player');
    },
    [load],
  );

  const goTo = useCallback(
    (i: number) => {
      if (i < 0 || i >= queue.length) return false;
      setIndex(i);
      load(queue[i]);
      return true;
    },
    [queue, load],
  );

  const next = useCallback(() => {
    goTo(index + 1);
  }, [goTo, index]);

  const prev = useCallback(() => {
    if (status.currentTime > 3) player.seekTo(0);
    else goTo(index - 1);
  }, [goTo, index, player, status.currentTime]);

  const toggle = useCallback(() => {
    if (status.playing) player.pause();
    else player.play();
  }, [player, status.playing]);

  const seekTo = useCallback(
    (seconds: number) => {
      player.seekTo(Math.max(0, seconds));
    },
    [player],
  );

  const stop = useCallback(() => {
    player.pause();
    setIndex(-1);
    setQueue([]);
    if (lockScreenActiveRef.current) {
      player.clearLockScreenControls();
      lockScreenActiveRef.current = false;
    }
  }, [player]);

  // Pasa automáticamente a la siguiente canción de la cola.
  useEffect(() => {
    if (status.didJustFinish && !finishedRef.current) {
      finishedRef.current = true;
      if (!goTo(index + 1)) {
        setIndex(-1);
        setQueue([]);
        if (lockScreenActiveRef.current) {
          player.clearLockScreenControls();
          lockScreenActiveRef.current = false;
        }
      }
    }
    if (!status.didJustFinish) finishedRef.current = false;
  }, [status.didJustFinish, goTo, index]);

  const value = useMemo(
    () => ({
      current,
      playing: status.playing,
      position: status.currentTime ?? 0,
      duration: status.duration ?? 0,
      play,
      toggle,
      next,
      prev,
      stop,
      seekTo,
    }),
    [current, status.playing, status.currentTime, status.duration, play, toggle, next, prev, stop],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function usePlayer(): PlayerValue {
  const v = useContext(Ctx);
  if (!v) throw new Error('usePlayer fuera de PlayerProvider');
  return v;
}
