"use client";

import { useLayoutEffect, useRef, useState } from "react";
import { useTranslator } from "@/app/interface-language";

const soundUntil = "cm:preview-sound-until";
const fiveMinutes = 5 * 60 * 1000;
let memoryUntil = 0;

function rememberedSound() {
  try {
    return Number(localStorage.getItem(soundUntil) ?? memoryUntil) > Date.now();
  } catch {
    return memoryUntil > Date.now();
  }
}

export function PreviewPlayer({
  video,
  url,
  name,
}: {
  video: boolean;
  url: string;
  name: string;
}) {
  const t = useTranslator();
  const ref = useRef<HTMLMediaElement | null>(null);
  const previous = useRef(true);
  const [muted, setMuted] = useState(true);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    previous.current = !rememberedSound();
    el.muted = previous.current;
    setMuted(el.muted);
    void el.play().catch(() => {});
  }, [url]);

  function volumeChanged() {
    const el = ref.current;
    if (!el || previous.current === el.muted) return;
    previous.current = el.muted;
    setMuted(el.muted);
    memoryUntil = el.muted ? 0 : Date.now() + fiveMinutes;
    try {
      localStorage.setItem(soundUntil, String(memoryUntil));
    } catch {
      /* Tab memory remains available. */
    }
  }

  const props = {
    src: url,
    controls: true,
    "aria-label": name,
    onVolumeChange: volumeChanged,
    ref: (node: HTMLMediaElement | null) => {
      ref.current = node;
    },
  };
  return (
    <div className="grid w-full min-w-0 gap-2">
      {video ? (
        <video
          {...props}
          playsInline
          className="max-h-[55vh] w-full bg-black object-contain"
        />
      ) : (
        <audio {...props} className="w-full" />
      )}
      <button
        type="button"
        className="justify-self-end rounded px-2 py-1 text-sm font-semibold text-accent hover:bg-tint"
        onClick={() => {
          if (ref.current) ref.current.muted = !ref.current.muted;
        }}
      >
        {muted ? t("Включить звук", "Unmute") : t("Выключить звук", "Mute")}
      </button>
    </div>
  );
}
