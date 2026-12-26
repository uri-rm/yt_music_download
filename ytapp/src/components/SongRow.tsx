import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import { Image, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, radius, spacing } from '../theme';
import { Group, Song } from '../types';
import { formatBytes } from '../utils/format';
import { coverUri } from '../services/files';

export function SongRow({
  song,
  groups,
  selected,
  selecting,
  playing,
  onPress,
  onLongPress,
}: {
  song: Song;
  groups: Group[];
  selected: boolean;
  selecting: boolean;
  playing: boolean;
  onPress: () => void;
  onLongPress?: () => void;
}) {
  const songGroups = groups.filter((g) => song.groupIds.includes(g.id));
  return (
    <Pressable
      onPress={onPress}
      onLongPress={onLongPress}
      style={[s.row, selected && { borderColor: colors.primary, backgroundColor: colors.surface2 }]}
    >
      {song.hasCover ? (
        <View style={[s.coverWrap, playing && s.playingCover]}>
          <Image source={{ uri: coverUri(song.id) }} style={s.cover} resizeMode="cover" />
        </View>
      ) : (
        <View style={[s.icon, playing && { backgroundColor: colors.primary }]}>
          <Ionicons name={playing ? 'musical-notes' : 'play'} size={18} color={playing ? '#fff' : colors.primaryLight} />
        </View>
      )}
      <View style={{ flex: 1 }}>
        <Text style={[s.title, playing && { color: colors.accent }]} numberOfLines={1}>
          {song.title}
        </Text>
        <View style={s.meta}>
          {songGroups.map((g) => (
            <View key={g.id} style={[s.tag, { backgroundColor: g.color + '26' }]}>
              <View style={[s.dot, { backgroundColor: g.color }]} />
              <Text style={[s.tagText, { color: g.color }]}>{g.name}</Text>
            </View>
          ))}
          <Text style={s.size}>{formatBytes(song.size)}</Text>
        </View>
      </View>
      {selecting && (
        <Ionicons
          name={selected ? 'checkmark-circle' : 'ellipse-outline'}
          size={24}
          color={selected ? colors.primary : colors.muted}
        />
      )}
    </Pressable>
  );
}

const s = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.md,
    marginBottom: spacing.sm,
    gap: spacing.md,
  },
  icon: {
    width: 56,
    height: 56,
    borderRadius: 12,
    backgroundColor: colors.surface2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  coverWrap: { width: 56, height: 56, borderRadius: 12, borderWidth: 1, borderColor: colors.border, overflow: 'hidden' },
  playingCover: { borderWidth: 2, borderColor: colors.primary },
  cover: { width: 56, height: 56 },
  title: { color: colors.text, fontSize: 15, fontWeight: '600' },
  meta: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', marginTop: 4, gap: 6 },
  tag: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 8, paddingVertical: 2, borderRadius: radius.pill },
  dot: { width: 6, height: 6, borderRadius: 3, marginRight: 5 },
  tagText: { fontSize: 11, fontWeight: '700' },
  size: { color: colors.muted, fontSize: 11 },
});
