"use client";

/**
 * Tooltip flottant de survol (standard marché : OnCrawl / GSC / Semrush).
 * À positionner dans un conteneur `relative` ; coordonnées en px locaux.
 */
export function HoverTipBox({
  x,
  y,
  children,
}: {
  x: number;
  y: number;
  children: React.ReactNode;
}) {
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 whitespace-nowrap rounded-[7px] border border-line-2 bg-bg-2 px-2.5 py-1.5 text-[12px] shadow-[0_8px_24px_rgba(16,24,40,0.14)]"
      style={{ left: x, top: y, transform: "translate(-50%, -110%)" }}
    >
      {children}
    </div>
  );
}
