"use client";

/**
 * F5-10 — Bibliothèque drawer pour ajouter un widget au dashboard.
 *
 * Affichée à droite quand le user clique "Ajouter un widget". Liste les
 * widgets de la registry, regroupés par catégorie. Bouton + par widget.
 */

import { Button } from "@/components/ui";
import { cn } from "@/lib/cn";
import { WIDGETS, type WidgetCategory } from "@/lib/dashboard/widgets";

interface WidgetLibraryProps {
  open: boolean;
  onClose: () => void;
  onAdd: (widgetId: string) => void;
  /** widget ids déjà dans la grille — affichés "déjà ajouté". */
  alreadyUsedIds?: string[];
}

const CATEGORY_LABELS: Record<WidgetCategory, string> = {
  kpi: "KPI",
  chart: "Graphiques",
  table: "Tableaux",
};

export function WidgetLibrary({
  open,
  onClose,
  onAdd,
  alreadyUsedIds = [],
}: WidgetLibraryProps) {
  if (!open) return null;

  const grouped: Record<WidgetCategory, typeof WIDGETS> = {
    kpi: [],
    chart: [],
    table: [],
  };
  for (const w of WIDGETS) {
    grouped[w.category].push(w);
  }

  return (
    <div
      className="fixed inset-0 z-40 flex"
      role="dialog"
      aria-modal="true"
      aria-label="Bibliothèque de widgets"
    >
      <button
        type="button"
        onClick={onClose}
        aria-label="Fermer la bibliothèque"
        className="flex-1 bg-black/50 backdrop-blur-sm"
      />
      <aside className="w-[420px] max-w-full overflow-y-auto border-l border-line bg-bg-2 px-5 py-6 shadow-[0_8px_40px_rgba(16,24,40,0.16)]">
        <header className="mb-5 flex items-center justify-between">
          <h2 className="m-0 text-[15px] font-bold text-text">
            Bibliothèque de widgets
          </h2>
          <Button variant="subtle" size="sm" onClick={onClose}>
            Fermer
          </Button>
        </header>

        {(Object.keys(grouped) as WidgetCategory[]).map((cat) => {
          const list = grouped[cat];
          if (list.length === 0) return null;
          return (
            <section key={cat} className="mb-6">
              <h3 className="mb-2 text-[10px] font-bold uppercase tracking-[0.18em] text-text-4">
                {CATEGORY_LABELS[cat]}
              </h3>
              <ul className="flex flex-col gap-2">
                {list.map((w) => {
                  const used = alreadyUsedIds.includes(w.id);
                  return (
                    <li
                      key={w.id}
                      className={cn(
                        "flex items-start justify-between gap-3 rounded-md border border-line bg-bg-2 px-3 py-2.5",
                        "hover:border-line-2",
                      )}
                    >
                      <div className="flex flex-col">
                        <span className="text-[13px] font-semibold text-text-2">
                          {w.title}
                        </span>
                        <span className="text-[11px] text-text-3">
                          {w.description}
                        </span>
                        {used && (
                          <span className="mt-1 text-[10px] uppercase tracking-[0.12em] text-text-4">
                            déjà présent
                          </span>
                        )}
                      </div>
                      <Button
                        variant="subtle"
                        size="sm"
                        onClick={() => onAdd(w.id)}
                        aria-label={`Ajouter ${w.title}`}
                      >
                        +
                      </Button>
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </aside>
    </div>
  );
}
