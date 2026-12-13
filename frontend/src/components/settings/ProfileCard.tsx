"use client";

/**
 * Carte Profil (Réglages) — refonte design Claude Design.
 *
 * L'app n'expose pas l'e-mail côté client (seul le rôle vit dans le cookie
 * non-HttpOnly `la_role`) : on affiche donc le rôle réel de la session. Le
 * sélecteur de langue est présent dans le design mais l'app est FR-only —
 * il est désactivé et annoncé comme tel.
 */

import { useEffect, useState } from "react";

const ROLE_COOKIE = "la_role";

function readRole(): string | null {
  const match = document.cookie
    .split("; ")
    .find((c) => c.startsWith(`${ROLE_COOKIE}=`));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : null;
}

export function ProfileCard() {
  const [role, setRole] = useState<string | null>(null);
  useEffect(() => {
    setRole(readRole());
  }, []);

  return (
    <div className="grid gap-3.5 sm:grid-cols-2">
      <label className="block">
        <span className="mb-[5px] block text-[11px] font-semibold text-text-2">
          Rôle de la session
        </span>
        <input
          value={role ?? "—"}
          readOnly
          className="w-full rounded-[7px] border border-line-2 bg-bg-3 px-2.5 py-[7px] text-[12.5px] text-text"
        />
      </label>
      <label className="block">
        <span className="mb-[5px] block text-[11px] font-semibold text-text-2">
          Langue
        </span>
        <select
          disabled
          title="Interface disponible en français uniquement pour l'instant"
          className="w-full rounded-[7px] border border-line-2 bg-bg-2 px-2.5 py-[7px] text-[12.5px] text-text disabled:opacity-60"
        >
          <option>Français</option>
        </select>
      </label>
    </div>
  );
}
