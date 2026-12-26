import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { usePlayer } from '../services/player';
import { coverUri } from '../services/files';
import { navigationRef } from '../navigation/navigationRef';
import { colors, spacing } from '../theme';
import { formatTime } from '../utils/format';

export function MiniPlayer() {
  const p = usePlayer();
  if (!p.current) return null;
  const pct = p.duration > 0 ? Math.min(1, p.position / p.duration) : 0;
  return (
    <View style={s.wrap}>
      <View style={s.progressBg}>
        <View style={[s.progress, { width: `${pct * 100}%` }]} />
      </View>
      <View style={s.row}>
        <Pressable
          style={s.mainArea}
          onPress={() => navigationRef.current?.navigate('Player')}
        >
          {p.current.hasCover ? (
            <Image source={{ uri: coverUri(p.current.id) }} style={s.cover} resizeMode="cover" />
          ) : (
            <View style={s.coverPlaceholder}>
              <Ionicons name="musical-notes" size={20} color="#fff" />
            </View>
          )}
          <View style={{ flex: 1 }}>
            <Text style={s.title} numberOfLines={1}>{p.current.title}</Text>
            <Text style={s.time}>{formatTime(p.position)} / {formatTime(p.duration)}</Text>
          </View>
        </Pressable>
        <Pressable onPress={p.prev} hitSlop={8} style={s.btn}>
          <Ionicons name="play-skip-back" size={22} color={colors.text} />
        </Pressable>
        <Pressable onPress={p.toggle} hitSlop={8} style={[s.btn, s.main]}>
          <Ionicons name={p.playing ? 'pause' : 'play'} size={22} color="#fff" />
        </Pressable>
        <Pressable onPress={p.next} hitSlop={8} style={s.btn}>
          <Ionicons name="play-skip-forward" size={22} color={colors.text} />
        </Pressable>
        <Pressable onPress={p.stop} hitSlop={8} style={s.btn}>
          <Ionicons name="close" size={20} color={colors.muted} />
        </Pressable>
      </View>
    </View>
  );
}

const s = StyleSheet.create({
  wrap: { backgroundColor: colors.surface2, borderTopWidth: 1, borderColor: colors.border },
  progressBg: { height: 2, backgroundColor: colors.border },
  progress: { height: 2, backgroundColor: colors.accent },
  row: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: spacing.md, paddingVertical: spacing.sm, gap: 6 },
  mainArea: { flex: 1, flexDirection: 'row', alignItems: 'center', gap: 8 },
  cover: { width: 40, height: 40, borderRadius: 10, marginRight: 6 },
  coverPlaceholder: { width: 40, height: 40, borderRadius: 10, backgroundColor: colors.primary, alignItems: 'center', justifyContent: 'center', marginRight: 6 },
  title: { color: colors.text, fontWeight: '700', fontSize: 14 },
  time: { color: colors.muted, fontSize: 11, marginTop: 2 },
  btn: { width: 36, height: 36, alignItems: 'center', justifyContent: 'center', borderRadius: 18 },
  main: { backgroundColor: colors.primary },
});
