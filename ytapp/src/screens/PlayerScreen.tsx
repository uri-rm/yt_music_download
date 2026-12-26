import { Ionicons } from '@expo/vector-icons';
import Slider from '@react-native-community/slider';
import React, { useEffect } from 'react';
import {
  BackHandler,
  Image,
  ImageBackground,
  Pressable,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { coverUri } from '../services/files';
import { usePlayer } from '../services/player';
import { useStore } from '../state/store';
import { colors, radius, spacing } from '../theme';
import { formatTime } from '../utils/format';

export default function PlayerScreen({ navigation }: any) {
  const player = usePlayer();
  const { state } = useStore();
  const insets = useSafeAreaInsets();
  const { width } = useWindowDimensions();

  useEffect(() => {
    if (!player.current) navigation.goBack();
  }, [player.current, navigation]);

  useEffect(() => {
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      navigation.goBack();
      return true;
    });
    return () => sub.remove();
  }, [navigation]);

  if (!player.current) return null;

  const song = player.current;
  const cover = coverUri(song.id);
  const groups = state.groups.filter((group) => song.groupIds.includes(group.id));
  const coverSize = width - spacing.xl * 2;

  const content = (
    <View style={[s.content, { paddingTop: insets.top + spacing.sm, paddingBottom: insets.bottom + spacing.xl }]}>
      <Pressable onPress={() => navigation.goBack()} hitSlop={12} style={s.minimize}>
        <Ionicons name="chevron-down" size={30} color={colors.text} />
      </Pressable>

      {song.hasCover ? (
        <Image source={{ uri: cover }} style={[s.cover, { width: coverSize, height: coverSize }]} resizeMode="cover" />
      ) : (
        <View style={[s.cover, s.placeholder, { width: coverSize, height: coverSize }]}>
          <Ionicons name="musical-notes" size={72} color={colors.primaryLight} />
        </View>
      )}

      <View style={s.info}>
        <Text style={s.title} numberOfLines={2}>{song.title}</Text>
        {!!groups.length && (
          <View style={s.tags}>
            {groups.map((group) => (
              <View key={group.id} style={[s.tag, { backgroundColor: group.color + '26' }]}>
                <View style={[s.dot, { backgroundColor: group.color }]} />
                <Text style={[s.tagText, { color: group.color }]}>{group.name}</Text>
              </View>
            ))}
          </View>
        )}
      </View>

      <View style={s.progress}>
        <Slider
          value={player.position}
          minimumValue={0}
          maximumValue={Math.max(player.duration, 1)}
          minimumTrackTintColor={colors.accent}
          maximumTrackTintColor={colors.border}
          thumbTintColor={colors.primaryLight}
          onSlidingComplete={(value) => player.seekTo(value)}
        />
        <View style={s.times}>
          <Text style={s.time}>{formatTime(player.position)}</Text>
          <Text style={s.time}>{formatTime(player.duration)}</Text>
        </View>
      </View>

      <View style={s.controls}>
        <Pressable onPress={player.prev} style={s.control}>
          <Ionicons name="play-skip-back" size={30} color={colors.text} />
        </Pressable>
        <Pressable onPress={player.toggle} style={s.play}>
          <Ionicons name={player.playing ? 'pause' : 'play'} size={38} color="#fff" />
        </Pressable>
        <Pressable onPress={player.next} style={s.control}>
          <Ionicons name="play-skip-forward" size={30} color={colors.text} />
        </Pressable>
      </View>
    </View>
  );

  if (song.hasCover) {
    return (
      <ImageBackground source={{ uri: cover }} blurRadius={30} style={s.background}>
        <View style={s.overlay}>{content}</View>
      </ImageBackground>
    );
  }
  return <View style={[s.background, { backgroundColor: colors.bg }]}>{content}</View>;
}

const s = StyleSheet.create({
  background: { flex: 1, backgroundColor: colors.bg },
  overlay: { flex: 1, backgroundColor: 'rgba(11, 6, 20, 0.70)' },
  content: { flex: 1, alignItems: 'center' },
  minimize: { alignSelf: 'flex-start', marginLeft: spacing.lg, marginBottom: spacing.sm, width: 44, height: 44, alignItems: 'center', justifyContent: 'center' },
  cover: { borderRadius: radius.lg, backgroundColor: colors.surface2 },
  placeholder: { alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: colors.border },
  info: { width: '100%', paddingHorizontal: spacing.xl, marginTop: spacing.xl },
  title: { color: colors.text, fontSize: 24, fontWeight: '800', textAlign: 'center' },
  tags: { flexDirection: 'row', justifyContent: 'center', flexWrap: 'wrap', marginTop: spacing.md, gap: 6 },
  tag: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 10, paddingVertical: 5, borderRadius: radius.pill },
  dot: { width: 7, height: 7, borderRadius: 4, marginRight: 6 },
  tagText: { fontSize: 12, fontWeight: '700' },
  progress: { width: '100%', paddingHorizontal: spacing.lg, marginTop: 'auto' },
  times: { flexDirection: 'row', justifyContent: 'space-between', paddingHorizontal: spacing.sm },
  time: { color: colors.muted, fontSize: 12 },
  controls: { flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 28, marginTop: spacing.lg },
  control: { width: 52, height: 52, alignItems: 'center', justifyContent: 'center' },
  play: { width: 76, height: 76, borderRadius: 38, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.primary, shadowColor: colors.primary, shadowOpacity: 0.5, shadowRadius: 18, elevation: 8 },
});
