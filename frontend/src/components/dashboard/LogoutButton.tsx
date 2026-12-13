/**
 * BFF auth (audit P0.1) — bouton Logout pour le sidebar.
 *
 * Visible uniquement quand une session est active (cookie non-HttpOnly
 * ``la_role`` — les tokens eux-mêmes sont HttpOnly et invisibles au JS).
 * Lecture dans un ``useEffect`` pour éviter une hydration mismatch — le
 * serveur ne rend pas le même HTML selon le cookie.
 */

"use client";

import { useEffect, useState } from "react";

import { hasSession, logout } from "@/lib/auth";
import { cn } from "@/lib/cn";

export function LogoutButton() {
  const [authed, setAuthed] = useState(false);

  useEffect(() => {
    setAuthed(hasSession());
  }, []);

  if (!authed) return null;
  // NB : pas de « Owner » en dur — le rôle réel est affiché par le footer
  // parent (SidebarUserFooter) ; ce bouton ne porte que l'action.

  return (
    <button
      type="button"
      onClick={async () => {
        // On attend la réponse du BFF (qui purge les cookies HttpOnly)
        // AVANT de naviguer : sinon le middleware voit encore une session
        // valide sur /login et renvoie vers /sessions. Plafonné à 2 s —
        // un user qui clique logout ne doit pas attendre un timeout
        // réseau (keepalive laisse la révocation finir côté serveur).
        try {
          await Promise.race([
            logout(),
            new Promise((resolve) => setTimeout(resolve, 2_000)),
          ]);
        } catch {
          // Réseau down : on navigue quand même.
        }
        // ``location.assign`` plutôt que ``router.push`` : on veut purger
        // le cache React Query (qui contient des réponses authentifiées)
        // en repartant from scratch sur la page login.
        window.location.assign("/login");
      }}
      className={cn(
        "rounded text-[10.5px] text-text-5",
        "transition-colors hover:text-text-3",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue",
      )}
    >
      Se déconnecter
    </button>
  );
}
