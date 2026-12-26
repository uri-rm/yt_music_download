import React, { useMemo, useState } from 'react';
import { FlatList, StyleSheet, View } from 'react-native';
import { SongPicker } from '../components/Pickers';
import { SongRow } from '../components/SongRow';
import { Button, EmptyState, Header, Screen } from '../components/ui';
import { usePlayer } from '../services/player';
import { useStore } from '../state/store';
import { spacing } from '../theme';

export default function GroupDetailScreen({ route, navigation }: any) {
  const { groupId } = route.params as { groupId: string };
  const { state, dispatch } = useStore();
  const player = usePlayer();
  const [selected, setSelected] = useState<string[]>([]);
  const [picker, setPicker] = useState(false);

  const group = state.groups.find((g) => g.id === groupId);
  const songs = useMemo(
    () => state.songs.filter((x) => x.groupIds.includes(groupId)).sort((a, b) => b.addedAt - a.addedAt),
    [state.songs, groupId],
  );
  const available = useMemo(() => state.songs.filter((x) => !x.groupIds.includes(groupId)), [state.songs, groupId]);
  const selecting = selected.length > 0;
  const toggle = (id: string) => setSelected((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  if (!group) return null;

  return (
    <Screen>
      <Header
        title={group.name}
        subtitle={`${songs.length} canciones`}
        onBack={() => navigation.goBack()}
      />
      <View style={s.actions}>
        <Button label="Reproducir" icon="play" disabled={!songs.length} onPress={() => player.play(songs[0], songs)} style={{ flex: 1 }} />
        <Button label="Agregar" icon="add" variant="ghost" onPress={() => setPicker(true)} />
      </View>
      <FlatList
        data={songs}
        keyExtractor={(x) => x.id}
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}
        ListEmptyComponent={<EmptyState icon="musical-notes" title="Grupo vacío" text="Pulsa “Agregar” para elegir canciones de tu biblioteca." />}
        renderItem={({ item }) => (
          <SongRow
            song={item}
            groups={state.groups}
            selecting={selecting}
            selected={selected.includes(item.id)}
            playing={player.current?.id === item.id && player.playing}
            onPress={() => (selecting ? toggle(item.id) : player.play(item, songs))}
            onLongPress={() => toggle(item.id)}
          />
        )}
      />
      {selecting && (
        <View style={s.bar}>
          <Button
            label={`Quitar ${selected.length} del grupo`}
            icon="remove-circle-outline"
            variant="danger"
            style={{ flex: 1 }}
            onPress={() => {
              dispatch({ type: 'group/unassign', songIds: selected, groupId });
              setSelected([]);
            }}
          />
          <Button label="Cancelar" variant="ghost" onPress={() => setSelected([])} />
        </View>
      )}
      <SongPicker
        visible={picker}
        songs={available}
        onClose={() => setPicker(false)}
        onConfirm={(ids) => dispatch({ type: 'group/assign', songIds: ids, groupId })}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  actions: { flexDirection: 'row', gap: spacing.sm, paddingHorizontal: spacing.lg, marginBottom: spacing.sm },
  bar: { flexDirection: 'row', gap: spacing.sm, padding: spacing.md },
});
