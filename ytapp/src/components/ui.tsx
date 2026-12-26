import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  TextInputProps,
  View,
  ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { colors, radius, spacing } from '../theme';

type IconName = React.ComponentProps<typeof Ionicons>['name'];

export function Screen({ children }: { children: React.ReactNode }) {
  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: colors.bg }} edges={['top']}>
      {children}
    </SafeAreaView>
  );
}

export function Header({
  title,
  subtitle,
  right,
  onBack,
}: {
  title: string;
  subtitle?: string;
  right?: React.ReactNode;
  onBack?: () => void;
}) {
  return (
    <View style={s.header}>
      {onBack && (
        <Pressable onPress={onBack} hitSlop={10} style={{ marginRight: spacing.sm }}>
          <Ionicons name="chevron-back" size={26} color={colors.text} />
        </Pressable>
      )}
      <View style={{ flex: 1 }}>
        <Text style={s.title} numberOfLines={1}>
          {title}
        </Text>
        {!!subtitle && <Text style={s.subtitle}>{subtitle}</Text>}
      </View>
      {right}
    </View>
  );
}

export function IconButton({
  icon,
  onPress,
  color = colors.text,
  loading,
  size = 22,
}: {
  icon: IconName;
  onPress: () => void;
  color?: string;
  loading?: boolean;
  size?: number;
}) {
  return (
    <Pressable onPress={onPress} hitSlop={8} style={s.iconBtn}>
      {loading ? <ActivityIndicator color={colors.primaryLight} /> : <Ionicons name={icon} size={size} color={color} />}
    </Pressable>
  );
}

export function Button({
  label,
  onPress,
  variant = 'primary',
  icon,
  disabled,
  loading,
  style,
}: {
  label: string;
  onPress: () => void;
  variant?: 'primary' | 'ghost' | 'danger';
  icon?: IconName;
  disabled?: boolean;
  loading?: boolean;
  style?: ViewStyle;
}) {
  const bg = variant === 'primary' ? colors.primary : variant === 'danger' ? colors.danger : 'transparent';
  const border = variant === 'ghost' ? colors.border : 'transparent';
  return (
    <Pressable
      onPress={onPress}
      disabled={disabled || loading}
      style={({ pressed }) => [
        s.btn,
        { backgroundColor: bg, borderColor: border, opacity: disabled ? 0.45 : pressed ? 0.8 : 1 },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color="#fff" />
      ) : (
        <>
          {icon && <Ionicons name={icon} size={18} color={colors.text} style={{ marginRight: 6 }} />}
          <Text style={s.btnText}>{label}</Text>
        </>
      )}
    </Pressable>
  );
}

export function Chip({
  label,
  active,
  color,
  onPress,
  onLongPress,
}: {
  label: string;
  active?: boolean;
  color?: string;
  onPress?: () => void;
  onLongPress?: () => void;
}) {
  const tint = color ?? colors.primary;
  return (
    <Pressable
      onPress={onPress}
      onLongPress={onLongPress}
      style={[s.chip, active && { backgroundColor: tint, borderColor: tint }]}
    >
      {color && !active && <View style={[s.dot, { backgroundColor: color }]} />}
      <Text style={[s.chipText, active && { color: '#fff', fontWeight: '700' }]}>{label}</Text>
    </Pressable>
  );
}

export function Badge({ label, tone = 'muted' }: { label: string; tone?: 'muted' | 'ok' | 'warn' | 'bad' | 'info' }) {
  const map = {
    muted: colors.muted,
    ok: colors.success,
    warn: colors.warning,
    bad: colors.danger,
    info: colors.accent,
  } as const;
  const c = map[tone];
  return (
    <View style={[s.badge, { borderColor: c + '66', backgroundColor: c + '1A' }]}>
      <Text style={[s.badgeText, { color: c }]}>{label}</Text>
    </View>
  );
}

export function EmptyState({ icon, title, text }: { icon: IconName; title: string; text?: string }) {
  return (
    <View style={s.empty}>
      <Ionicons name={icon} size={46} color={colors.primary} />
      <Text style={[s.title, { fontSize: 18, marginTop: spacing.md }]}>{title}</Text>
      {!!text && <Text style={[s.subtitle, { textAlign: 'center', marginTop: 4 }]}>{text}</Text>}
    </View>
  );
}

export function Field({
  label,
  rightElement,
  ...props
}: { label?: string; rightElement?: React.ReactNode } & TextInputProps) {
  return (
    <View style={{ marginBottom: spacing.md }}>
      {!!label && <Text style={s.label}>{label}</Text>}
      <View style={rightElement ? s.inputWithAction : undefined}>
        <TextInput
          placeholderTextColor={colors.muted}
          selectionColor={colors.accent}
          autoCapitalize="none"
          autoCorrect={false}
          {...props}
          style={[s.input, rightElement ? { paddingRight: 52 } : null, props.style]}
        />
        {rightElement && <View style={s.inputAction}>{rightElement}</View>}
      </View>
    </View>
  );
}

export const cardStyle: ViewStyle = {
  backgroundColor: colors.surface,
  borderRadius: radius.lg,
  borderWidth: 1,
  borderColor: colors.border,
  padding: spacing.lg,
};

const s = StyleSheet.create({
  header: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: spacing.lg, paddingVertical: spacing.md },
  title: { color: colors.text, fontSize: 26, fontWeight: '800' },
  subtitle: { color: colors.muted, fontSize: 13, marginTop: 2 },
  iconBtn: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center' },
  btn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 13,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.md,
    borderWidth: 1,
  },
  btnText: { color: colors.text, fontWeight: '700', fontSize: 15 },
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: radius.pill,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    marginRight: spacing.sm,
  },
  chipText: { color: colors.muted, fontSize: 13, fontWeight: '600' },
  dot: { width: 8, height: 8, borderRadius: 4, marginRight: 6 },
  badge: { paddingHorizontal: 8, paddingVertical: 3, borderRadius: radius.pill, borderWidth: 1, marginRight: 6 },
  badgeText: { fontSize: 11, fontWeight: '700' },
  empty: { alignItems: 'center', justifyContent: 'center', padding: spacing.xl * 1.5 },
  label: { color: colors.muted, fontSize: 12, fontWeight: '700', marginBottom: 6, textTransform: 'uppercase' },
  input: {
    backgroundColor: colors.surface2,
    color: colors.text,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
  },
  inputWithAction: { position: 'relative' },
  inputAction: {
    position: 'absolute',
    right: 4,
    top: 4,
    bottom: 4,
    width: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
});
