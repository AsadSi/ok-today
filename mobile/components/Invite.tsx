import { useState } from 'react';
import { Platform, Share, View } from 'react-native';
import QRCode from 'react-native-qrcode-svg';

import { createInvite } from '@/lib/private';
import { useApp } from '@/state/app';
import { Button, ErrorText, Field, T } from './ui';

/** Name + optional email → an emailed invite, or a link and QR code to share. */
export function Invite({ onCreated }: { onCreated?: () => void }) {
  const { t, reload, errorText } = useApp();
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ url: string; email: string | null } | null>(null);
  const [copied, setCopied] = useState(false);

  async function create() {
    setBusy(true);
    setError(null);
    const to = email.trim() || null;
    try {
      const invite_url = await createInvite(name.trim(), to);
      setResult({ url: invite_url, email: to });
      await reload();
      onCreated?.();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function share(url: string) {
    if (Platform.OS === 'web') {
      await navigator.clipboard.writeText(url).then(() => setCopied(true), () => {});
    } else {
      await Share.share({ message: t.inviteMessage(url) });
    }
  }

  if (result) {
    return (
      <View style={{ gap: 16 }}>
        {result.email ? (
          <T center accessibilityLiveRegion="polite">{t.inviteSent(result.email)}</T>
        ) : (
          <>
            <View accessible accessibilityLabel="QR" style={{ alignSelf: 'center', padding: 16, borderRadius: 20, backgroundColor: 'white' }}>
              <QRCode value={result.url} size={200} />
            </View>
            <T center muted>{t.inviteReady}</T>
            <T center variant="small" selectable>{result.url}</T>
            <Button label={copied ? t.copied : t.share} onPress={() => void share(result.url)} />
          </>
        )}
        <Button kind="quiet" label={t.inviteAnother} onPress={() => { setResult(null); setName(''); setEmail(''); setCopied(false); }} />
      </View>
    );
  }

  return (
    <View style={{ gap: 16 }}>
      <Field label={t.contactName} placeholder={t.contactNamePlaceholder} value={name} onChangeText={setName} maxLength={60} />
      <Field label={t.contactEmail} value={email} onChangeText={setEmail} keyboardType="email-address" autoCapitalize="none" autoCorrect={false} />
      <T variant="small" muted>{t.contactEmailHint}</T>
      <ErrorText>{error}</ErrorText>
      <Button label={t.createInvite} disabled={busy || !name.trim()} onPress={() => void create()} />
    </View>
  );
}
