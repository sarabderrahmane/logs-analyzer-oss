/**
 * Credentials admin déterministes du backend e2e (``tests/e2e_serve.py``).
 * Fixture de test exposée dans le repo — ne JAMAIS réutiliser en prod.
 */
export const E2E_ADMIN_EMAIL = "admin-e2e@example.com";
export const E2E_ADMIN_PASSWORD = "e2e-admin-password";

/** storageState partagé par les specs authentifiées (généré par auth.setup.ts). */
export const STORAGE_STATE_PATH = "e2e/.auth/user.json";
