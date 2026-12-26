import { Ionicons } from '@expo/vector-icons';
import React, { useState } from 'react';
import { Alert, FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { GroupEditor } from '../components/Pickers';
import { EmptyState, Header, IconButton, Screen } from '../components/ui';
import { newId, useStore } from '../state/store';
import { colors, radius, spacing } from '../theme';
import { Group } from '../types';

export default function GroupsScreen({ navigation }: any) {
  const { state, dispatch } = useStore();
  const [editing, setEditing] = useState<Group | null>(null);
  const [open, setOpen] = useState(false);

  const countOf = (id: string) => state.songs.filter((x) => x.groupIds.includes(id)).length;

  const save = (name: string, color: string) => {
    if (editing) dispatch({ type: 'group/update', id: editing.id, patch: { name, color } });
    else dispatch({ type: 'group/add', group: { id: newId(), name, color, createdAt: Date.now() } });
    setOpen(false);
    setEditing(null);
  };

  const menu = (g: Group) =>
    Alert.alert(g.name, undefined, [
      {
        text: 'Editar',
        onPress: () => {
          setEditing(g);
          setOpen(true);
        },
      },
      {
        text: 'Eliminar grupo',
        style: 'destructive',
        onPress: () =>
          Alert.alert('Eliminar grupo', 'Las canciones no se borran, solo dejan de pertenecer al grupo.', [
            { text: 'Cancelar', style: 'cancel' },
            { text: 'Eliminar', style: 'destructive', onPress: () => dispatch({ type: 'group/remove', id: g.id }) },
          ]),
      },
      { text: 'Cancelar', style: 'cancel' },
    ]);

  return (
    <Screen>
      <Header
        title="Grupos"
        subtitle="Organiza por género, artista o ánimo"
        right={
          <IconButton
            icon="add-circle"
            size={30}
            color={colors.primaryLight}
            onPress={() => {
              setEditing(null);
              setOpen(true);
            }}
          />
        }
      />
      <FlatList
        data={state.groups}
        keyExtractor={(g) => g.id}
        numColumns={2}
        columnWrapperStyle={{ gap: spacing.md }}
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120, gap: spacing.md }}
        ListEmptyComponent={
          <EmptyState icon="albums" title="Sin grupos" text="Crea uno, por ejemplo “J-Pop”, y agrupa tus canciones." />
        }
        renderItem={({ item }) => (
          <Pressable
            style={[s.card, { borderColor: item.color + '88' }]}
            onPress={() => navigation.navigate('GroupDetail', { groupId: item.id })}
            onLongPress={() => menu(item)}
          >
            <View style={[s.badge, { backgroundColor: item.color }]}>
              <Ionicons name="albums" size={22} color="#fff" />
            </View>
            <Text style={s.name} numberOfLines={1}>
              {item.name}
            </Text>
            <Text style={s.count}>{countOf(item.id)} canciones</Text>
          </Pressable>
        )}
      />
      <GroupEditor
        visible={open}
        initial={editing}
        onSave={save}
        onClose={() => {
          setOpen(false);
          setEditing(null);
        }}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  card: {
    flex: 1,
    backgroundColor: colors.surface,
    borderRadius: radius.lg,
    borderWidth: 1,
    padding: spacing.lg,
    minHeight: 130,
    justifyContent: 'flex-end',
  },
  badge: { width: 44, height: 44, borderRadius: 14, alignItems: 'center', justifyContent: 'center', marginBottom: spacing.md },
  name: { color: colors.text, fontSize: 17, fontWeight: '800' },
  count: { color: colors.muted, fontSize: 12, marginTop: 2 },
});
