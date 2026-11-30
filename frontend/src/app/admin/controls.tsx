"use client";

import { useState, useTransition } from "react";
import { useTranslator, useInterfaceLanguage } from "../interface-language";
import { selectInterfaceLanguage } from "../language-action";
import { logoutAction } from "../login/actions";

export function AdminControls() {
  const t = useTranslator();
  const language = useInterfaceLanguage();
  const [error, setError] = useState("");
  const [pending, start] = useTransition();
  return (
    <div className="flex items-center gap-3">
      {(["ru", "en"] as const).map((lang) => (
        <button
          key={lang}
          type="button"
          disabled={pending}
          aria-pressed={lang === language}
          className="aria-pressed:underline"
          onClick={() => start(() => selectInterfaceLanguage(lang))}
        >
          {lang.toUpperCase()}
        </button>
      ))}
      <button
        disabled={pending}
        onClick={() => start(async () => setError(await logoutAction()))}
      >
        {t("Выйти", "Sign out")}
      </button>
      {error && <span role="alert">{error}</span>}
    </div>
  );
}
