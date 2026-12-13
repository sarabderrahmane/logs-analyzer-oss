"use client";

/**
 * T-F-53 — Historique des dernières requêtes (localStorage, 20 max).
 */
interface Props {
  history: string[];
  onSelect: (sql: string) => void;
  onClear: () => void;
}

export function QueryHistory({ history, onSelect, onClear }: Props) {
  if (history.length === 0) {
    return (
      <p className="text-[12px] text-text-3">
        Pas encore d'historique. Vos requêtes seront sauvegardées localement.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <h3 className="text-[12px] font-bold text-text">
          Historique ({history.length})
        </h3>
        <button
          type="button"
          onClick={onClear}
          className="text-[10px] text-text-3 hover:text-red"
        >
          Effacer
        </button>
      </div>
      <ul className="flex max-h-72 flex-col gap-1 overflow-y-auto">
        {history.map((sql, idx) => (
          <li key={`${idx}-${sql.slice(0, 20)}`}>
            <button
              type="button"
              onClick={() => onSelect(sql)}
              className="block w-full truncate rounded border border-line bg-bg-2 px-2 py-1 text-left font-mono text-[10px] text-text-2 hover:border-blue hover:text-text"
            >
              {sql.replace(/\s+/g, " ").slice(0, 120)}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
