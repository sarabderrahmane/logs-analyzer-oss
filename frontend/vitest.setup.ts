import "@testing-library/jest-dom/vitest";
import { afterEach } from "vitest";
import { cleanup, configure } from "@testing-library/react";

// En suite complète (97 fichiers en parallèle), les findBy/waitFor qui
// attendent un fetch simulé dépassent parfois le délai par défaut de 1 s :
// les tests Ga4SyncPanel et MatomoSyncPanel passaient seuls et échouaient
// en suite. 5 s laisse de la marge sans masquer un vrai blocage.
configure({ asyncUtilTimeout: 5000 });

afterEach(() => {
  cleanup();
});
