"use client";
import { useEffect, useRef, useState } from "react";
import { useTranslator } from "@/app/interface-language";
import { field, fieldLabel, secondaryButton } from "@/app/ui-styles";
import { uploadMediaVersion } from "@/app/projects/[id]/knowledge/upload-media";
import type { MusicTrack, MusicWorkspace } from "@/lib/music";
import { apiError } from "@/lib/api-error";
import { saveMusicStart } from "./actions";

export type ReelMusic = { track: MusicTrack; start_ms: number; volume: number };

export function MusicPanel({ library, reel, onBusy, active = true }: {
  library: MusicWorkspace;
  active?: boolean;
  reel?: { mix: ReelMusic | null; change: (mix: ReelMusic | null) => void };
  onBusy?: (busy: boolean) => void;
}) {
  const t = useTranslator();
  const [tracks, setTracks] = useState(library.tracks);
  const [editing, setEditing] = useState(library.tracks[0]?.id ?? "");
  const [start, setStart] = useState(library.tracks[0]?.start_ms ?? 0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const fileInput = useRef<HTMLInputElement>(null);
  const player = useRef<HTMLAudioElement>(null);
  const track = reel ? reel.mix?.track : tracks.find(item => item.id === editing);
  const offset = reel?.mix?.start_ms ?? start;
  const volume = reel?.mix?.volume ?? 1;

  useEffect(() => {
    if (!active) player.current?.pause();
  }, [active]);

  function select(item?: MusicTrack) {
    setMessage("");
    setError("");
    if (reel) reel.change(item ? { track: item, start_ms: item.start_ms, volume: library.default_volume } : null);
    else { setEditing(item?.id ?? ""); setStart(item?.start_ms ?? 0); }
  }

  function cue(ms: number) {
    if (!track) return;
    const value = Math.max(0, Math.min(track.duration_ms - 1, Math.round(ms)));
    if (reel?.mix) reel.change({ ...reel.mix, start_ms: value });
    else setStart(value);
    if (player.current && player.current.readyState > 0) player.current.currentTime = value / 1000;
    setMessage("");
  }

  async function upload(file: File) {
    setError("");
    setMessage("");
    if (!file.name.toLowerCase().endsWith(".mp3")) {
      setError(t("Выберите MP3-файл.", "Choose an MP3 file."));
      return;
    }
    setBusy(true);
    onBusy?.(true);
    try {
      const { node, version } = await uploadMediaVersion(library.project, library.folder, file);
      if (!node.music_duration_ms) throw new Error(t("Не удалось прочитать MP3-файл.", "Could not read the MP3 file."));
      const added: MusicTrack = {
        id: node.id, name: node.name, code: node.public_id, version_id: version.id,
        version: version.version, revision: node.revision, duration_ms: node.music_duration_ms, start_ms: 0,
      };
      setTracks(previous => [...previous, added]);
      select(added);
    } catch (reason) {
      const fallback = t("Не удалось загрузить MP3-файл.", "Could not upload the MP3 file.");
      setError(apiError(t, reason instanceof Error ? reason.message : "", fallback));
    } finally { setBusy(false); onBusy?.(false); }
  }

  async function save() {
    if (!track) return;
    setBusy(true);
    setError("");
    try {
      const failure = await saveMusicStart(track.id, start, track.revision);
      if (failure) { setError(failure); return; }
      setTracks(previous => previous.map(item => item.id === track.id ? { ...item, start_ms: start, revision: item.revision + 1 } : item));
      setMessage(t("Время начала сохранено.", "Start time saved."));
    } catch { setError(t("Не удалось сохранить время начала.", "Could not save start time.")); }
    finally { setBusy(false); }
  }

  return <fieldset disabled={busy} className="grid min-w-0 gap-3">
    <legend className="mb-2 font-bold">{reel ? t("Фоновая музыка", "Background music") : t("Мои треки", "My tracks")}</legend>
    <div className="flex flex-wrap items-end gap-3">
      {(reel || tracks.length > 0) && <label className={fieldLabel + " min-w-44 flex-1"}>
        {t("Трек", "Track")}
        <select className={field} value={track?.id ?? ""} onChange={event => select(tracks.find(item => item.id === event.target.value))}>
          {reel && <option value="">{t("Без музыки", "No music")}</option>}
          {tracks.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>}
      <input ref={fileInput} hidden type="file" accept=".mp3,audio/mpeg" onChange={event => {
        const file = event.target.files?.[0];
        event.target.value = "";
        if (file) void upload(file);
      }} />
      <button type="button" className={secondaryButton} onClick={() => fileInput.current?.click()}>{t("+ Добавить MP3", "+ Add MP3")}</button>
    </div>
    {busy && <p role="status">{t("Сохранение…", "Saving…")}</p>}
    {track && <div className="grid gap-4 rounded-xl border border-line p-4">
      <audio key={track.version_id} controls preload="metadata" ref={player} className="w-full"
        aria-label={t("Предпросмотр трека", "Track preview") + " · " + track.name}
        src={`/files/${track.code}/${track.version}`}
        onError={() => setError(t("Не удалось воспроизвести трек.", "Could not play this track."))}
        onLoadedMetadata={event => { event.currentTarget.currentTime = offset / 1000; event.currentTarget.volume = volume; }} />
      <div className="flex flex-wrap items-end gap-3">
        <label className={fieldLabel}>{t("Начало в треке, сек.", "Track start, seconds")}
          <input type="number" className={field + " max-w-40"} min="0" max={(track.duration_ms - 1) / 1000}
            step="0.001" value={offset / 1000} onChange={event => cue(Number(event.target.value) * 1000)} />
        </label>
        <button type="button" className={secondaryButton} onClick={() => cue((player.current?.currentTime ?? 0) * 1000)}>
          {t("Взять позицию плеера", "Use player position")}
        </button>
      </div>
      {reel?.mix && <label className={fieldLabel}>
        {t("Громкость музыки", "Music volume")} · {Math.round(volume * 100)}%
        <input type="range" min="0" max="1" step="0.01" value={volume} className="w-full accent-accent"
          onChange={event => { const next = Number(event.target.value); reel.change({ track, start_ms: offset, volume: next }); if (player.current) player.current.volume = next; }} />
        <span className="text-sm font-normal text-muted">{t("По умолчанию", "Default")} · {Math.round(library.default_volume * 100)}%</span>
      </label>}
      {!reel && <button type="button" disabled={start === track.start_ms} className={secondaryButton + " justify-self-start disabled:opacity-50"} onClick={save}>
        {t("Сохранить начало", "Save start time")}
      </button>}
    </div>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </fieldset>;
}
