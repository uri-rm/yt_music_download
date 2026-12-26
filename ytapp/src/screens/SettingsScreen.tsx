import { Ionicons } from '@expo/vector-icons';
import React, { useEffect, useState } from 'react';
import { Alert, Linking, Pressable, ScrollView, Text, View } from 'react-native';
import { ApiError, createApi } from '../api/client';
import { Button, cardStyle, Field, Header, Screen } from '../components/ui';
import { useSync } from '../services/sync';
import { useStore } from '../state/store';
import { colors, spacing } from '../theme';
import { FileSystem } from '../services/files';

export default function SettingsScreen() {
  const { state, dispatch } = useStore();
  const sync = useSync();
  const [serverUrl, setServerUrl] = useState(state.settings.serverUrl);
  const [apiKey, setApiKey] = useState(state.settings.apiKey);
  const [deviceId, setDeviceId] = useState(state.settings.deviceId);
  const [showApiKey, setShowApiKey] = useState(false);
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; msg: string } | null>(null);
  const [restoring, setRestoring] = useState(false);

  useEffect(() => {
    setServerUrl(state.settings.serverUrl);
    setApiKey(state.settings.apiKey);
    setDeviceId(state.settings.deviceId);
  }, [state.settings]);

  const normalized = () => {
    let u = serverUrl.trim();
    if (u && !/^https?:\/\//i.test(u)) u = `http://${u}`;
    return u.replace(/\/+$/, '');
  };

  const onServerUrlChange = (value: string) => {
    const trimmed = value.trim();
    if (!trimmed) {
      setServerUrl('');
      return;
    }
    if (/^https?:\/\//i.test(trimmed)) {
      setServerUrl(trimmed);
      return;
    }
    if (/^https?:?/i.test(trimmed) && !trimmed.includes('.')) {
      setServerUrl(trimmed);
      return;
    }
    setServerUrl(`http://${trimmed}`);
  };

  const save = () => {
    if (!/^[A-Za-z0-9_.-]{1,64}$/.test(deviceId.trim())) {
      Alert.alert('ID de dispositivo inválido', 'Usa letras, números, punto, guion o guion bajo (máx. 64).');
      return;
    }
    dispatch({ type: 'settings', patch: { serverUrl: normalized(), apiKey: apiKey.trim(), deviceId: deviceId.trim() } });
    Alert.alert('Guardado', 'Ajustes actualizados.');
  };

  const test = async () => {
    setTesting(true);
    setResult(null);
    try {
      await createApi({ serverUrl: normalized(), apiKey: apiKey.trim(), deviceId: deviceId.trim() }).health();
      setResult({ ok: true, msg: 'Conexión correcta con el servidor.' });
    } catch (e) {
      setResult({ ok: false, msg: e instanceof ApiError ? e.message : 'Error de conexión' });
    } finally {
      setTesting(false);
    }
  };

  const startRestore = () => {
    Alert.alert(
      'Restaurar desde Drive',
      'Se descargarán los archivos. Recomendamos Wi-Fi y mantener el PC encendido en la misma red.',
      [
        { text: 'Cancelar', style: 'cancel' },
        {
          text: 'Restaurar',
          onPress: async () => {
            setRestoring(true);
            Alert.alert(
              'Descarga iniciada',
              'Los archivos se están recuperando desde Drive. Puede tomar bastante tiempo; mantén el teléfono conectado a Wi-Fi y deja abierta la app.',
            );
            try {
              const state = await sync.startRestore();
              if (state.total_bytes > 0) {
                const freeBytes = await FileSystem.getFreeDiskStorageAsync();
                if (freeBytes < state.total_bytes) {
                  Alert.alert(
                    'Espacio insuficiente',
                    `Necesitas al menos ${Math.ceil(state.total_bytes / 1024 / 1024)} MB libres.`,
                  );
                }
              }
            } catch (e: any) {
              Alert.alert('No se pudo iniciar la restauración', e?.message ?? 'Error desconocido');
            } finally {
              setRestoring(false);
            }
          },
        },
      ],
    );
  };

  return (
    <Screen>
      <Header title="Ajustes" subtitle="Conexión con tu backend local" />
      <ScrollView contentContainerStyle={{ padding: spacing.lg, paddingBottom: 120 }} keyboardShouldPersistTaps="handled">
        <Field
          label="URL del servidor"
          placeholder="http://192.168.1.50:8000"
          value={serverUrl}
          onChangeText={onServerUrlChange}
          onBlur={() => setServerUrl(normalized())}
          keyboardType="url"
        />
        <Field
          label="API key (opcional)"
          placeholder="X-API-Key"
          value={apiKey}
          onChangeText={setApiKey}
          secureTextEntry={!showApiKey}
          rightElement={
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={showApiKey ? 'Ocultar API key' : 'Mostrar API key'}
              hitSlop={8}
              onPress={() => setShowApiKey((visible) => !visible)}
            >
              <Ionicons name={showApiKey ? 'eye-off-outline' : 'eye-outline'} size={22} color={colors.primaryLight} />
            </Pressable>
          }
        />
        <Field label="ID de este dispositivo" value={deviceId} onChangeText={setDeviceId} />

        <Button label="Probar conexión" icon="pulse" variant="ghost" onPress={test} loading={testing} style={{ marginBottom: spacing.md }} />
        {result && (
          <Text style={{ color: result.ok ? colors.success : colors.danger, marginBottom: spacing.md }}>{result.msg}</Text>
        )}
        <Button label="Guardar" icon="save-outline" onPress={save} style={{ marginBottom: spacing.xl }} />

        <Text style={{ color: colors.muted, fontSize: 12, fontWeight: '700', marginBottom: 8, textTransform: 'uppercase' }}>
          Reproducción en segundo plano
        </Text>
        <Text style={{ color: colors.muted, fontSize: 13, lineHeight: 19, marginBottom: spacing.sm }}>
          En Samsung, Xiaomi, Huawei, Oppo y otros teléfonos, permite batería "Sin restricciones" si la reproducción se detiene al bloquear o salir de la app.
        </Text>
        <Button
          label="Permitir reproducción en segundo plano"
          icon="battery-charging-outline"
          variant="ghost"
          onPress={() => Linking.openSettings()}
          style={{ marginBottom: spacing.xl }}
        />

        <Text style={{ color: colors.muted, fontSize: 12, fontWeight: '700', marginBottom: 8, textTransform: 'uppercase' }}>
          Respaldo en la nube
        </Text>
        <Button
          label="Restaurar desde Drive"
          icon="cloud-download-outline"
          variant="ghost"
          onPress={startRestore}
          loading={restoring}
          style={{ marginBottom: spacing.md }}
        />
        {sync.restoreState?.state === 'active' && (
          <View style={[cardStyle, { marginBottom: spacing.xl }]}>
            <Text style={{ color: colors.text, fontWeight: '700' }}>
              Restaurando {sync.restoreState.delivered} de {sync.restoreState.total}
            </Text>
            <View style={{ height: 6, borderRadius: 3, backgroundColor: colors.border, marginVertical: spacing.sm, overflow: 'hidden' }}>
              <View style={{
                height: 6,
                width: `${sync.restoreState.total ? Math.round(sync.restoreState.delivered / sync.restoreState.total * 100) : 0}%`,
                backgroundColor: colors.primary,
              }} />
            </View>
            {!!sync.restoreState.failed && (
              <Text style={{ color: colors.danger, fontSize: 12 }}>Fallidos: {sync.restoreState.failed}</Text>
            )}
            <Button
              label="Cancelar"
              icon="close-circle-outline"
              variant="danger"
              onPress={() => sync.cancelRestore()}
              style={{ marginTop: spacing.sm }}
            />
          </View>
        )}
        {sync.restoreState?.state === 'done' && (
          <Text style={{ color: colors.success, marginBottom: spacing.xl, fontSize: 12 }}>
            Restauración terminada: {sync.restoreState.delivered} restauradas, {sync.restoreState.skipped} omitidas, {sync.restoreState.failed} fallidas.
          </Text>
        )}

        <Text style={{ color: colors.muted, fontSize: 12, fontWeight: '700', marginBottom: 8, textTransform: 'uppercase' }}>
          Sincronización
        </Text>
        <Text style={[cardStyle as object, { color: colors.text, marginBottom: spacing.md }] as any}>
          {sync.lastSync ? `Última: ${new Date(sync.lastSync).toLocaleString()}` : 'Aún sin sincronizar'}
          {sync.lastError ? `\n${sync.lastError}` : ''}
        </Text>
        <Button label="Buscar pendientes ahora" icon="cloud-download-outline" variant="ghost" loading={sync.syncing} onPress={() => sync.syncNow(false)} />
      </ScrollView>
    </Screen>
  );
}
