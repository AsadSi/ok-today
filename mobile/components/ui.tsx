import type { ReactNode } from 'react';
import { Pressable, ScrollView, Text, TextInput, View, type TextInputProps, type TextProps } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useApp } from '@/state/app';

const VARIANTS = {
  title: { fontSize: 28, fontWeight: '700' },
  heading: { fontSize: 20, fontWeight: '600' },
  body: { fontSize: 17, fontWeight: '400' },
  small: { fontSize: 15, fontWeight: '400' },
} as const;

export function T({ variant = 'body', muted, color, center, style, ...props }: TextProps & { variant?: keyof typeof VARIANTS; muted?: boolean; color?: string; center?: boolean }) {
  const { theme, largeText } = useApp();
  const v = VARIANTS[variant];
  return (
    <Text
      accessibilityRole={variant === 'title' ? 'header' : undefined}
      {...props}
      style={[{ fontSize: v.fontSize * (largeText ? 1.25 : 1), fontWeight: v.fontWeight, color: color ?? (muted ? theme.muted : theme.text), textAlign: center ? 'center' : undefined }, style]}
    />
  );
}

export function Screen({ children, footer }: { children: ReactNode; footer?: ReactNode }) {
  const { theme } = useApp();
  const insets = useSafeAreaInsets();
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: theme.bg }}
      keyboardShouldPersistTaps="handled"
      automaticallyAdjustKeyboardInsets
      contentContainerStyle={{ flexGrow: 1, padding: 20, paddingTop: insets.top + 20, paddingBottom: insets.bottom + 20, width: '100%', maxWidth: 520, alignSelf: 'center' }}
    >
      <View style={{ flexGrow: 1, gap: 16 }}>{children}</View>
      {footer ? <View style={{ gap: 8, paddingTop: 24 }}>{footer}</View> : null}
    </ScrollView>
  );
}

export function Card({ children }: { children: ReactNode }) {
  const { theme } = useApp();
  return <View style={{ backgroundColor: theme.card, borderRadius: 20, padding: 16, gap: 12, borderWidth: 1, borderColor: theme.border }}>{children}</View>;
}

export function Button({ label, onPress, kind = 'primary', disabled, accessibilityLabel }: { label: string; onPress: () => void; kind?: 'primary' | 'quiet' | 'danger'; disabled?: boolean; accessibilityLabel?: string }) {
  const { theme } = useApp();
  const primary = kind === 'primary';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => ({ minHeight: 52, borderRadius: 999, paddingHorizontal: 20, paddingVertical: 12, justifyContent: 'center', alignItems: 'center', backgroundColor: primary ? theme.accent : 'transparent', opacity: disabled ? 0.4 : pressed ? 0.8 : 1 })}
    >
      <T center color={primary ? theme.onAccent : kind === 'danger' ? theme.red : theme.accent} style={{ fontWeight: '600' }}>{label}</T>
    </Pressable>
  );
}

export function Choice<V extends string>({ options, value, onChange }: { options: { value: V; label: string }[]; value: V; onChange: (v: V) => void }) {
  const { theme } = useApp();
  return (
    <View accessibilityRole="radiogroup" style={{ gap: 8 }}>
      {options.map((o) => {
        const on = o.value === value;
        return (
          <Pressable key={o.value} accessibilityRole="radio" accessibilityLabel={o.label} accessibilityState={{ checked: on }} aria-checked={on} onPress={() => onChange(o.value)}
            style={{ minHeight: 52, borderRadius: 16, paddingHorizontal: 16, paddingVertical: 12, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', backgroundColor: theme.card, borderWidth: 2, borderColor: on ? theme.accent : theme.border }}>
            <T style={{ flexShrink: 1, fontWeight: on ? '600' : '400' }}>{o.label}</T>
            <T color={theme.accent} aria-hidden>{on ? '✓' : ''}</T>
          </Pressable>
        );
      })}
    </View>
  );
}

export function Field({ label, ...props }: TextInputProps & { label: string }) {
  const { theme, largeText } = useApp();
  return (
    <View style={{ gap: 6 }}>
      <T variant="small" muted>{label}</T>
      <TextInput accessibilityLabel={label} placeholderTextColor={theme.muted} {...props}
        style={{ minHeight: 52, borderRadius: 16, paddingHorizontal: 16, fontSize: largeText ? 21 : 17, color: theme.text, backgroundColor: theme.card, borderWidth: 1, borderColor: theme.border }} />
    </View>
  );
}

export function ErrorText({ children }: { children: string | null }) {
  const { theme } = useApp();
  return children ? <T accessibilityLiveRegion="polite" role="alert" center color={theme.amber}>{children}</T> : null;
}
