import { StatusBar } from 'expo-status-bar';
import React from 'react';
import { ActivityIndicator, View } from 'react-native';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import RootNavigator from './src/navigation/RootNavigator';
import { PlayerProvider } from './src/services/player';
import { SyncProvider } from './src/services/sync';
import { StoreProvider, useStore } from './src/state/store';
import { colors } from './src/theme';

function Gate() {
  const { state } = useStore();
  if (!state.hydrated) {
    return (
      <View style={{ flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center' }}>
        <ActivityIndicator color={colors.primary} size="large" />
      </View>
    );
  }
  return (
    <SyncProvider>
      <PlayerProvider>
        <RootNavigator />
      </PlayerProvider>
    </SyncProvider>
  );
}

export default function App() {
  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <StoreProvider>
        <Gate />
      </StoreProvider>
    </SafeAreaProvider>
  );
}
