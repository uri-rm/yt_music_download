import * as Clipboard from 'expo-clipboard';
import React, { useState } from 'react';
import { Alert, FlatList, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { GroupPicker } from '../components/Pickers';
import { Badge, Button, cardStyle, Chip, EmptyState, Field, Header, Screen } from '../components/ui';
import { useSync } from '../services/sync';
import { useStore } from '../state/store';
import { colors, spacing } from '../theme';
import { BackupStatus, DeliveryStatus, DownloadStatus, Job } from '../types';
import { isYoutubeUrl } from '../utils/format';

const STATUS: Record<DownloadStatus, { label: string; tone: 'muted' | 'ok' | 'warn' | 'bad' | 'info' }> = {
  PENDING: { label: 'En cola', tone: 'muted' },
  DOWNLOADING: { label: 'Descargando…', tone: 'info' },
  PROCESSING: { label: 'Reconstruyendo…', tone: 'info' },
  READY: { label: 'Listo', tone: 'ok' },
  FAILED: { label: 'Falló', tone: 'bad' },
};
const DELIVERY: Record<DeliveryStatus, { label: string; tone: 'muted' | 'ok' | 'warn' }> = {
  NOT_READY: { label: 'Entrega: —', tone: 'muted' },
  PENDING: { label: 'Entrega pendiente', tone: 'warn' },
  DELIVERED: { label: 'En el teléfono', tone: 'ok' },
};
const BACKUP: Record<BackupStatus, { label: string; tone: 'muted' | 'ok' | 'warn' | 'bad' | 'info' } | null> = {
  DISABLED: null,
  NOT_QUEUED: null,
  QUEUED: { label: 'Drive: en cola', tone: 'warn' },
  UPLOADING: { label: 'Drive: subiendo', tone: 'info' },
  UPLOADED: { label: 'Drive ✓', tone: 'ok' },
  FAILED: { label: 'Drive: falló', tone: 'bad' },
};

function JobCard({ job, groupName, onRetryBackup, onRemove }: { job: Job; groupName?: string; onRetryBackup: () => void; onRemove: () => void }) {
  const st = STATUS[job.status];
  const dl = DELIVERY[job.delivery_status];
  const bk = BACKUP[job.backup_status];
  return (
    <View style={[cardStyle, { marginBottom: spacing.sm }]}>
      <Text style={s.jobTitle} numberOfLines={2}>
        {job.title ?? job.url}
      </Text>
      <View style={s.badges}>
        <Badge label={st.label} tone={st.tone} />
        {job.status === 'READY' && <Badge label={dl.label} tone={dl.tone} />}
        {bk && <Badge label={bk.label} tone={bk.tone} />}
        {!!groupName && <Badge label={`# ${groupName}`} tone="info" />}
      </View>
      {!!job.error && <Text style={s.err}>{job.error}</Text>}
      {!!job.backupError && job.backup_status === 'FAILED' && <Text style={s.err}>Drive: {job.backupError}</Text>}
      <View style={s.jobActions}>
        {job.backup_status === 'FAILED' && <Button label="Reintentar Drive" variant="ghost" onPress={onRetryBackup} />}
        {(job.status === 'FAILED' || job.delivery_status === 'DELIVERED') && (
          <Button label="Quitar" variant="ghost" onPress={onRemove} />
        )}
      </View>
    </View>
  );
}

export default function AddScreen({ navigation }: any) {
  const { state, dispatch, ensureGroup } = useStore();
  const sync = useSync();
  const [url, setUrl] = useState('');
  const [groupId, setGroupId] = useState<string | null>(null);
  const [picker, setPicker] = useState(false);
  const [sending, setSending] = useState(false);

  const configured = !!state.settings.serverUrl;
  const valid = isYoutubeUrl(url);

  const paste = async () => setUrl((await Clipboard.getStringAsync()).trim());

  const send = async () => {
    setSending(true);
    try {
      await sync.sendUrl(url, groupId);
      setUrl('');
    } catch (e: any) {
      Alert.alert('No se pudo enviar', e?.message ?? 'Error desconocido');
    } finally {
      setSending(false);
    }
  };

  return (
    <Screen>
      <Header title="Agregar" subtitle="Envía un enlace de YouTube a tu servidor" />
      <FlatList
        data={state.jobs}
        keyExtractor={(j) => j.id}
        contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }}
        refreshControl={
          <RefreshControl refreshing={sync.syncing} onRefresh={() => sync.syncNow(false)} tintColor={colors.accent} colors={[colors.primary]} />
        }
        ListHeaderComponent={
          <View style={{ marginBottom: spacing.lg }}>
            {!configured && (
              <View style={[cardStyle, { borderColor: colors.warning, marginBottom: spacing.lg }]}>
                <Text style={{ color: colors.text, marginBottom: spacing.sm }}>
                  Primero configura la dirección de tu servidor.
                </Text>
                <Button label="Ir a Ajustes" onPress={() => navigation.navigate('Ajustes')} />
              </View>
            )}

            <View style={cardStyle}>
              <Field
                label="Enlace de YouTube"
                placeholder="https://youtu.be/…"
                value={url}
                onChangeText={setUrl}
                keyboardType="url"
              />
              {!!url && !valid && <Text style={s.err}>Debe ser un enlace de youtube.com o youtu.be</Text>}
              <Button label="Pegar del portapapeles" icon="clipboard-outline" variant="ghost" onPress={paste} style={{ marginBottom: spacing.md }} />

              <Text style={s.label}>Grupo (opcional)</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginBottom: spacing.md }}>
                <Chip label="Sin grupo" active={groupId === null} onPress={() => setGroupId(null)} />
                {state.groups.map((g) => (
                  <Chip key={g.id} label={g.name} color={g.color} active={groupId === g.id} onPress={() => setGroupId(g.id)} />
                ))}
                <Chip label="+ Nuevo" onPress={() => setPicker(true)} />
              </ScrollView>

              <Button label="Enviar al servidor" icon="cloud-upload-outline" onPress={send} disabled={!valid || !configured} loading={sending} />
            </View>

            <Text style={[s.label, { marginTop: spacing.xl }]}>Actividad</Text>
          </View>
        }
        ListEmptyComponent={<EmptyState icon="time-outline" title="Sin actividad" text="Tus envíos y su progreso aparecerán aquí." />}
        renderItem={({ item }) => (
          <JobCard
            job={item}
            groupName={state.groups.find((g) => g.id === item.groupId)?.name}
            onRetryBackup={() => sync.retryBackup(item.id).catch((e) => Alert.alert('Error', e.message))}
            onRemove={() => dispatch({ type: 'job/remove', id: item.id })}
          />
        )}
      />

      <GroupPicker
        visible={picker}
        title="Elegir grupo"
        groups={state.groups}
        onPick={(g) => {
          setGroupId(g.id);
          setPicker(false);
        }}
        onCreate={(name) => {
          setGroupId(ensureGroup(name).id);
          setPicker(false);
        }}
        onClose={() => setPicker(false)}
      />
    </Screen>
  );
}

const s = StyleSheet.create({
  label: { color: colors.muted, fontSize: 12, fontWeight: '700', textTransform: 'uppercase', marginBottom: 8 },
  jobTitle: { color: colors.text, fontSize: 15, fontWeight: '600' },
  badges: { flexDirection: 'row', flexWrap: 'wrap', gap: 4, marginTop: spacing.sm },
  err: { color: colors.danger, fontSize: 12, marginTop: 6, marginBottom: 6 },
  jobActions: { flexDirection: 'row', gap: spacing.sm, marginTop: spacing.sm },
});
