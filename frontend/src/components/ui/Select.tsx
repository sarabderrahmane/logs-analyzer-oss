"use client";

import { forwardRef, type SelectHTMLAttributes } from "react";

import { cn } from "@/lib/cn";

export interface SelectProps
  extends SelectHTMLAttributes<HTMLSelectElement> {}

/**
 * Native <select> stylé pour la refonte claire — garde la sémantique a11y
 * du select natif (focus, navigation clavier, lecteur d'écran).
 *
 * Radix a un Select.Root plus riche mais ce composant volontaire est
 * réservé aux flux simples (filtres, tri).
 */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  function Select({ className, children, ...rest }, ref) {
    return (
      <select
        ref={ref}
        className={cn(
          "w-full appearance-none rounded-[7px] border border-line-2 bg-bg-2",
          "px-3 py-2 pr-9 text-[13px] text-text",
          "transition-[border-color,box-shadow] duration-150",
          "focus-visible:outline-none focus-visible:border-blue focus-visible:ring-2 focus-visible:ring-blue/25",
          "disabled:opacity-50 disabled:cursor-not-allowed",
          // chevron drawn via background-image so we stay 100% className-based
          "bg-[length:14px] bg-no-repeat bg-[right_12px_center]",
          "bg-[image:var(--select-chevron)]",
          className,
        )}
        {...rest}
      >
        {children}
      </select>
    );
  },
);
