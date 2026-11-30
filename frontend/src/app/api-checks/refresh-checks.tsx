"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { useTranslator } from "@/app/interface-language";
import { secondaryButton } from "@/app/ui-styles";

export function RefreshChecks() {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const t = useTranslator();
  return (
    <button
      type="button"
      className={secondaryButton}
      disabled={pending}
      onClick={() => startTransition(() => router.refresh())}
    >
      {pending
        ? t("Проверяем…", "Checking…")
        : t("Обновить проверку", "Refresh checks")}
    </button>
  );
}
