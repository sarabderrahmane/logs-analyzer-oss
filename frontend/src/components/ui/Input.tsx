"use client";

import { forwardRef, type InputHTMLAttributes } from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const inputStyles = cva(
  [
    "w-full rounded-[7px] border bg-bg-2 text-text",
    "px-3 py-2 text-[13px]",
    "placeholder:text-text-5",
    "transition-[border-color,box-shadow] duration-150",
    "focus-visible:outline-none focus-visible:border-blue focus-visible:ring-2 focus-visible:ring-blue/25",
    "disabled:opacity-50 disabled:cursor-not-allowed",
  ],
  {
    variants: {
      tone: {
        default: "border-line-2",
        error:
          "border-red focus-visible:border-red focus-visible:ring-red/25",
      },
      monospaced: {
        true: "font-mono tabular-nums",
        false: "",
      },
    },
    defaultVariants: {
      tone: "default",
      monospaced: false,
    },
  },
);

export interface InputProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, "size">,
    VariantProps<typeof inputStyles> {}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { className, tone, monospaced, ...rest },
  ref,
) {
  return (
    <input
      ref={ref}
      className={cn(inputStyles({ tone, monospaced }), className)}
      {...rest}
    />
  );
});
