import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useMemo, useState } from 'react';
import { Alert, BackHandler, FlatList, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { SongRow } from '../components/SongRow';
import { GroupPicker } from '../components/Pickers';
import { Button, Chip, EmptyState, Header, IconButton, Screen } from '../components/ui';
import { deleteSongFile } from '../services/files';
import { usePlayer } from '../services/player';
import { useSync } from '../services/sync';
import { useStore } from '../state/store';
import { colors, radius, spacing } from '../theme';

export default function LibraryScreen() {
  const { state, dispatch, ensureGroup } = useStore();
  const player = usePlayer();
  const sync = useSync();

  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<'all' | 'none' | string>('all');
  const [selected, setSelected] = useState<string[]>([]);
  const [picker, setPicker] = useState(false);
  const selecting = selected.length > 0;

  const songs = useMemo(() => {
    const q = query.trim().toLowerCase();
    return state.songs
      .filter((s) => {
        if (filter === 'none' && s.groupIds.length) return false;
        if (filter !== 'all' && filter !== 'none' && !s.groupIds.includes(filter)) return false;
        return !q || s.title.toLowerCase().includes(q);
      })
      .sort((a, b) => b.addedAt - a.addedAt);
  }, [state.songs, filter, query]);

  // El botón "atrás" de Android cancela la selección.
  useEffect(() => {
    if (!selecting) return;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => {
      setSelected([]);
      return true;
    });
    return () => sub.remove();
  }, [selecting]);

  const toggle = (id: string) => setSelected((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  const assign = (groupId: string) => {
    dispatch({ type: 'group/assign', songIds: selected, groupId });
    setSelected([]);
    setPicker(false);
  };

  const removeFromGroup = () => {
    if (filter === 'all' || filter === 'none') return;
    dispatch({ type: 'group/unassign', songIds: selected, groupId: filter });
    setSelected([]);
  };

  const remove = () => {
    Alert.alert('Eliminar canciones', `¿Eliminar ${selected.length} canción(es) del teléfono?`, [
      { text: 'Cancelar', style: 'cancel' },
      {
        text: 'Eliminar',
        style: 'destructive',
        onPress: async () => {
          if (player.current && selected.includes(player.current.id)) player.stop();
          await Promise.all(selected.map(deleteSongFile));
          dispatch({ type: 'song/remove', ids: selected });
          setSelected([]);
        },
      },
    ]);
  };

  const activeGroup = state.groups.find((g) => g.id === filter);

  return (
    <Screen>
      {selecting ? (
        <Header
          title={`${selected.length} seleccionada${selected.length > 1 ? 's' : ''}`}
          right={
            <View style={{ flexDirection: 'row' }}>
              <IconButton icon="checkmark-done" onPress={() => setSelected(songs.map((s) => s.id))} />
              <IconButton icon="close" onPress={() => setSelected([])} />
            </View>
          }
        />
      ) : (
        <Header
          title="Biblioteca"
          subtitle={`${state.songs.length} canciones · ${state.groups.length} grupos`}
          right={<IconButton icon="cloud-download-outline" loading={sync.syncing} onPress={() => sync.syncNow(false)} />}
        />
      )}

      {!!sync.lastError && <Text style={s.error}>{sync.lastError}</Text>}

      {!selecting && (
        <View style={s.search}>
          <Ionicons name="search" size={18} color={colors.muted} />
          <TextInput
            style={s.searchInput}
            placeholder="Buscar canción…"
            placeholderTextColor={colors.muted}
            value={query}
            onChangeText={setQuery}
            selectionColor={colors.accent}
          />
        </View>
      )}

      <View style={{ height: 46 }}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.chips}>
          <Chip label="Todas" active={filter === 'all'} onPress={() => setFilter('all')} />
          <Chip label="Sin grupo" active={filter === 'none'} onPress={() => setFilter('none')} />
          {state.groups.map((g) => (
            <Chip key={g.id} label={g.name} color={g.color} active={filter === g.id} onPress={() => setFilter(g.id)} />
          ))}
        </ScrollView>
      </View>

      {!selecting && songs.length > 0 && (
        <View style={s.playAll}>
          <Button
            label={activeGroup ? `Reproducir ${activeGroup.name}` : 'Reproducir todo'}
            icon="play"
            onPress={() => player.play(songs[0], songs)}
          />
        </View>
      )}

      <FlatList
        data={songs}
        keyExtractor={(x) => x.id}
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}
        ListEmptyComponent={
          state.songs.length ? (
            <EmptyState
              icon="musical-notes"
              title="Sin resultados"
              text="Prueba con otro filtro."
            />
          ) : (
            <View>
              <EmptyState
                icon="musical-notes"
                title="Tu biblioteca está vacía"
                text="¿Reinstalaste? Restaura tu música desde Drive."
              />
              <Button
                label="Restaurar desde Drive"
                icon="cloud-download-outline"
                variant="ghost"
                onPress={() => Alert.alert(
                  'Restaurar desde Drive',
                  'Se descargarán los archivos. Recomendamos Wi-Fi.',
                  [
                    { text: 'Cancelar', style: 'cancel' },
                    {
                      text: 'Restaurar',
                      onPress: () => {
                        Alert.alert(
                          'Descarga iniciada',
                          'Los archivos se están recuperando desde Drive. Puede tomar bastante tiempo; mantén el teléfono en Wi-Fi.',
                        );
                        sync.startRestore().catch((e) => Alert.alert('Error', e.message));
                      },
                    },
                  ],
                )}
              />
            </View>
          )
        }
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
        <View style={s.actions}>
          <Button label="Agrupar" icon="albums" onPress={() => setPicker(true)} style={{ flex: 1 }} />
          {!!activeGroup && <Button label="Quitar" variant="ghost" icon="remove-circle-outline" onPress={removeFromGroup} />}
          <Button label="" variant="danger" icon="trash-outline" onPress={remove} />
        </View>
      )}

      <GroupPicker
        visible={picker}
        title={`Agrupar ${selected.length} canción(es) en…`}
        groups={state.groups}
        onPick={(g) => assign(g.id)}
        onCreate={(name) => assign(ensureGroup(name).id)}
        onClose={() => setPicker(false)}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  error: { color: colors.danger, paddingHorizontal: spacing.lg, marginBottom: spacing.sm, fontSize: 12 },
  search: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    marginHorizontal: spacing.lg,
    marginBottom: spacing.md,
    paddingHorizontal: spacing.md,
  },
  searchInput: { flex: 1, color: colors.text, paddingVertical: 10, paddingHorizontal: spacing.sm, fontSize: 15 },
  chips: { paddingHorizontal: spacing.lg, alignItems: 'center' },
  playAll: { paddingHorizontal: spacing.lg, paddingTop: spacing.sm },
  actions: {
    flexDirection: 'row',
    gap: spacing.sm,
    padding: spacing.md,
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderColor: colors.border,
  },
});
