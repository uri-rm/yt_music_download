import { Ionicons } from '@expo/vector-icons';
import React, { useMemo, useState } from 'react';
import { FlatList, Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { colors, groupColors, radius, spacing } from '../theme';
import { Group, Song } from '../types';
import { Button, Field } from './ui';

function Sheet({ visible, onClose, title, children }: { visible: boolean; onClose: () => void; title: string; children: React.ReactNode }) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={s.backdrop} onPress={onClose} />
      <View style={s.sheet}>
        <View style={s.handle} />
        <View style={s.sheetHeader}>
          <Text style={s.sheetTitle}>{title}</Text>
          <Pressable onPress={onClose} hitSlop={10}>
            <Ionicons name="close" size={24} color={colors.muted} />
          </Pressable>
        </View>
        {children}
      </View>
    </Modal>
  );
}

/** Elegir un grupo existente o crear uno nuevo (ej. "J-Pop"). */
export function GroupPicker({
  visible,
  title,
  groups,
  onPick,
  onCreate,
  onClose,
}: {
  visible: boolean;
  title: string;
  groups: Group[];
  onPick: (group: Group) => void;
  onCreate: (name: string) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState('');
  const submit = () => {
    if (!name.trim()) return;
    onCreate(name.trim());
    setName('');
  };
  return (
    <Sheet visible={visible} onClose={onClose} title={title}>
      <FlatList
        data={groups}
        keyExtractor={(g) => g.id}
        style={{ maxHeight: 260 }}
        ListEmptyComponent={<Text style={s.hint}>Aún no hay grupos. Crea el primero abajo.</Text>}
        renderItem={({ item }) => (
          <Pressable style={s.item} onPress={() => onPick(item)}>
            <View style={[s.swatch, { backgroundColor: item.color }]} />
            <Text style={s.itemText}>{item.name}</Text>
            <Ionicons name="chevron-forward" size={18} color={colors.muted} />
          </Pressable>
        )}
      />
      <View style={{ marginTop: spacing.md }}>
        <Field label="Nuevo grupo" placeholder="Ej. J-Pop" value={name} onChangeText={setName} onSubmitEditing={submit} />
        <Button label="Crear y usar" icon="add" onPress={submit} disabled={!name.trim()} />
      </View>
    </Sheet>
  );
}

/** Seleccionar varias canciones (que aún no estén en el grupo) para añadirlas. */
export function SongPicker({
  visible,
  songs,
  onConfirm,
  onClose,
}: {
  visible: boolean;
  songs: Song[];
  onConfirm: (ids: string[]) => void;
  onClose: () => void;
}) {
  const [sel, setSel] = useState<string[]>([]);
  const [q, setQ] = useState('');
  const list = useMemo(() => songs.filter((x) => x.title.toLowerCase().includes(q.toLowerCase())), [songs, q]);
  const toggle = (id: string) => setSel((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const close = () => {
    setSel([]);
    setQ('');
    onClose();
  };
  return (
    <Sheet visible={visible} onClose={close} title="Agregar canciones">
      <Field placeholder="Buscar…" value={q} onChangeText={setQ} />
      <FlatList
        data={list}
        keyExtractor={(x) => x.id}
        style={{ maxHeight: 320 }}
        ListEmptyComponent={<Text style={s.hint}>No hay canciones disponibles para agregar.</Text>}
        renderItem={({ item }) => {
          const on = sel.includes(item.id);
          return (
            <Pressable style={s.item} onPress={() => toggle(item.id)}>
              <Ionicons name={on ? 'checkmark-circle' : 'ellipse-outline'} size={22} color={on ? colors.primary : colors.muted} />
              <Text style={[s.itemText, { marginLeft: spacing.md }]} numberOfLines={1}>
                {item.title}
              </Text>
            </Pressable>
          );
        }}
      />
      <Button
        label={sel.length ? `Agregar ${sel.length}` : 'Agregar'}
        icon="add"
        disabled={!sel.length}
        style={{ marginTop: spacing.md }}
        onPress={() => {
          onConfirm(sel);
          close();
        }}
      />
    </Sheet>
  );
}

/** Crear o editar un grupo (nombre + color). */
export function GroupEditor({
  visible,
  initial,
  onSave,
  onClose,
}: {
  visible: boolean;
  initial?: Group | null;
  onSave: (name: string, color: string) => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? '');
  const [color, setColor] = useState(initial?.color ?? groupColors[0]);
  React.useEffect(() => {
    setName(initial?.name ?? '');
    setColor(initial?.color ?? groupColors[0]);
  }, [initial, visible]);
  return (
    <Sheet visible={visible} onClose={onClose} title={initial ? 'Editar grupo' : 'Nuevo grupo'}>
      <Field label="Nombre" placeholder="Ej. J-Pop" value={name} onChangeText={setName} />
      <Text style={s.label}>Color</Text>
      <View style={s.colors}>
        {groupColors.map((c) => (
          <Pressable
            key={c}
            onPress={() => setColor(c)}
            style={[s.colorDot, { backgroundColor: c }, color === c && { borderColor: '#fff', borderWidth: 3 }]}
          />
        ))}
      </View>
      <Button label="Guardar" disabled={!name.trim()} onPress={() => onSave(name.trim(), color)} />
    </Sheet>
  );
}

const s = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: '#000A' },
  sheet: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 24,
    borderTopRightRadius: 24,
    padding: spacing.lg,
    paddingBottom: spacing.xl * 1.5,
    borderTopWidth: 1,
    borderColor: colors.border,
  },
  handle: { alignSelf: 'center', width: 44, height: 4, borderRadius: 2, backgroundColor: colors.border, marginBottom: spacing.md },
  sheetHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: spacing.md },
  sheetTitle: { color: colors.text, fontSize: 18, fontWeight: '800', flex: 1 },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  itemText: { color: colors.text, fontSize: 15, flex: 1, fontWeight: '600' },
  swatch: { width: 16, height: 16, borderRadius: 8, marginRight: spacing.md },
  hint: { color: colors.muted, paddingVertical: spacing.md },
  label: { color: colors.muted, fontSize: 12, fontWeight: '700', marginBottom: 8, textTransform: 'uppercase' },
  colors: { flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginBottom: spacing.lg },
  colorDot: { width: 36, height: 36, borderRadius: 18, borderWidth: 0 },
});
