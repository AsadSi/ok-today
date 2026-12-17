import { useEffect, useState } from 'react';
import { Switch, View } from 'react-native';

import { api } from '@/lib/api';
import { getItem, setItem } from '@/lib/storage';
import { useApp } from '@/state/app';
import { Button, Card, ErrorText, Field, T } from './ui';

type Place = { id: number; name: string; admin1?: string; country?: string; latitude: number; longitude: number };

export function HeatMode() {
  const { t, theme, me, update, lang, errorText } = useApp();
  const s = me?.schedule;
  const [query, setQuery] = useState('');
  const [places, setPlaces] = useState<Place[] | null>(null);
  const [cityName, setCityName] = useState('');
  const [picking, setPicking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    // The server only gets rounded coordinates. The city's name stays on the phone.
    void getItem('ok.city').then((v) => setCityName(v ?? ''));
  }, []);
  if (!s) return null;

  async function save(heat: boolean, city: { lat: number; lon: number } | null) {
    if (!s) return false;
    setError(null);
    try {
      update(await api.saveSchedule({ rhythm: s.rhythm, due_time: s.due_time, heat_mode: heat, city }));
      return true;
    } catch (e) {
      setError(errorText(e));
      return false;
    }
  }

  async function search() {
    setError(null);
    try {
      // Straight from the phone to Open-Meteo, by name. Never GPS.
      const r = await fetch(`https://geocoding-api.open-meteo.com/v1/search?count=5&language=${lang}&name=${encodeURIComponent(query.trim())}`);
      if (!r.ok) throw new Error();
      setPlaces(((await r.json()) as { results?: Place[] }).results ?? []);
    } catch {
      setError(t.errorGeneric);
    }
  }

  async function pick(p: Place) {
    if (!(await save(true, { lat: p.latitude, lon: p.longitude }))) return;
    setCityName(p.name);
    void setItem('ok.city', p.name);
    setPicking(false);
    setPlaces(null);
    setQuery('');
  }

  return (
    <>
      <T variant="heading">{t.heat}</T>
      <Card>
        <View style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 48, gap: 12 }}>
          <T style={{ flexShrink: 1 }}>{t.heatToggle}</T>
          <Switch accessibilityLabel={t.heatToggle} value={s.heat_mode} onValueChange={(v) => void save(v, s.city)} trackColor={{ true: theme.accent }} />
        </View>
        <T variant="small" muted>{t.heatBody}</T>
        {s.heat_mode && s.city && !picking ? (
          <>
            {cityName ? <T>{cityName}</T> : null}
            <Button kind="quiet" label={t.changeCity} onPress={() => setPicking(true)} />
          </>
        ) : null}
        {s.heat_mode && (!s.city || picking) ? (
          <>
            <Field label={t.city} value={query} onChangeText={setQuery} onSubmitEditing={() => query.trim() && void search()} autoCorrect={false} returnKeyType="search" />
            <Button kind="quiet" label={t.search} disabled={!query.trim()} onPress={() => void search()} />
            {places?.length === 0 ? <T muted>{t.noCities}</T> : null}
            {places?.map((p) => (
              <Button key={p.id} kind="quiet" label={[p.name, p.admin1, p.country].filter(Boolean).join(', ')} onPress={() => void pick(p)} />
            ))}
          </>
        ) : null}
        <ErrorText>{error}</ErrorText>
      </Card>
    </>
  );
}
