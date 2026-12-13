/**
 * Design system atomique (T-F-02).
 *
 * Conventions :
 * - 100% Tailwind utilities, jamais de `style={{}}` inline
 * - tokens couleur définis via `@theme` dans `globals.css`
 * - variantes via `class-variance-authority`
 * - a11y : focus-visible explicite, aria-* sur composants interactifs,
 *   contrastes WCAG AA (text-text-3 sur bg-2 = ~7:1).
 */

export { Button, buttonStyles } from "./Button";
export type { ButtonProps } from "./Button";

export { Input } from "./Input";
export type { InputProps } from "./Input";

export { Select } from "./Select";
export type { SelectProps } from "./Select";

export { StatusBadge } from "./StatusBadge";
export type { StatusBadgeProps } from "./StatusBadge";

export { KpiCard } from "./KpiCard";
export type { KpiCardProps } from "./KpiCard";

export { SectionCard, AccentLine } from "./SectionCard";
export type { SectionCardProps } from "./SectionCard";

export { Tooltip } from "./Tooltip";
export type { TooltipProps } from "./Tooltip";

export { Skeleton } from "./Skeleton";
export type { SkeletonProps } from "./Skeleton";

export { LazyOnVisible } from "./LazyOnVisible";

export { ErrorState } from "./ErrorState";
export type { ErrorStateProps } from "./ErrorState";

export { Eyebrow } from "./Eyebrow";
export type { EyebrowProps } from "./Eyebrow";

export { SkipLink } from "./SkipLink";

export { DataTable } from "./DataTable";
export type { DataTableProps, DataTablePersistKey } from "./DataTable";

export { DataTableToolbar } from "./DataTableToolbar";
export type { DataTableToolbarProps } from "./DataTableToolbar";

export { ExportButton } from "./ExportButton";
export type { ExportButtonProps } from "./ExportButton";
