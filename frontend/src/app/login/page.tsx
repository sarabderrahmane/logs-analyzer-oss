/**
 * BFF auth (audit P0.1) — Page de login.
 *
 * Pas dans le ``(shell)`` (qui sert l'UI authentifiée) — le login doit être
 * accessible sans session. Posté contre ``POST /api/auth/login`` (route
 * handler Next) qui relaie au backend et pose les tokens en cookies
 * ``HttpOnly`` : aucun JWT ne transite par le JS du navigateur.
 *
 * Comportement :
 * - Succès → cookies posés par la réponse, redirige vers ``/sessions``.
 * - 401 → message d'erreur sous le formulaire (mauvais credentials).
 * - 503 → message "Auth non configurée" (l'admin doit poser les env vars).
 * - 5xx / network → message générique.
 *
 * Délibérément minimal pour cette tranche : pas de "remember me", pas de
 * lien "mot de passe oublié" (admin unique, l'opérateur reset via env),
 * pas de captcha (le rate-limit middleware backend gate déjà à 30 req/min).
 */

"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { login } from "@/lib/auth";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const result = await login(email, password);
      if (result.status === 503) {
        setError(
          "Auth non configurée côté serveur. " +
            "Définis JWT_SECRET, ADMIN_EMAIL et ADMIN_PASSWORD_ARGON2 puis redémarre. " +
            `(${result.message ?? ""})`,
        );
        return;
      }
      if (result.status === 401) {
        setError("Email ou mot de passe incorrect.");
        return;
      }
      if (!result.ok) {
        setError(`Erreur ${result.status} : ${result.message ?? "Erreur inconnue"}`);
        return;
      }
      // ``location.assign`` plutôt que router.push : le middleware doit
      // revoir la requête avec les nouveaux cookies (garde de route).
      window.location.assign("/sessions");
    } catch {
      setError("Impossible de joindre le serveur. Vérifie la connexion.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-bg-2 px-4">
      <div className="w-full max-w-sm">
        <h1 className="mb-2 text-2xl font-bold tracking-tight text-text">
          logs-analyzer
        </h1>
        <p className="mb-6 text-sm text-text-5">
          Connexion administrateur
        </p>
        <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] font-semibold text-text-3">Email</span>
            <Input
              type="email"
              name="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              disabled={submitting}
            />
          </label>
          <label className="flex flex-col gap-1.5">
            <span className="text-[12px] font-semibold text-text-3">
              Mot de passe
            </span>
            <Input
              type="password"
              name="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              disabled={submitting}
            />
          </label>
          {error && (
            <div
              role="alert"
              className="rounded-md border border-red-2/40 bg-red-2/10 px-3 py-2 text-[12px] text-red-2"
            >
              {error}
            </div>
          )}
          <Button type="submit" variant="primary" disabled={submitting}>
            {submitting ? "Connexion…" : "Se connecter"}
          </Button>
        </form>
      </div>
    </main>
  );
}
