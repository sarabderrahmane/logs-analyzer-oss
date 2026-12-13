"use client";

import { forwardRef, type ButtonHTMLAttributes } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/cn";

const buttonStyles = cva(
  [
    "inline-flex items-center justify-center gap-2",
    "rounded-[7px] font-semibold tracking-tight",
    "transition-[box-shadow,transform,background,border-color,color,filter] duration-150",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue focus-visible:ring-offset-2 focus-visible:ring-offset-bg-2",
    "disabled:opacity-50 disabled:pointer-events-none",
    "no-underline",
  ],
  {
    variants: {
      // Refonte : boutons pleins et sobres (couleur unie, pas de glow).
      variant: {
        primary: [
          "text-white border-0 bg-blue",
          "hover:brightness-110 active:translate-y-px",
        ],
        ghost: [
          "border border-line-2 bg-bg-2 text-text-2",
          "hover:border-[#c4cedc] hover:bg-[#f6f8fb] hover:text-text",
        ],
        danger: [
          "text-white border-0 bg-red",
          "hover:brightness-110 active:translate-y-px",
        ],
        subtle: [
          "border border-line bg-bg-2 text-text-2",
          "hover:border-line-2 hover:bg-[#f6f8fb] hover:text-text",
        ],
      },
      size: {
        sm: "px-3 py-1.5 text-xs",
        md: "px-4 py-2 text-[13px]",
        lg: "px-5 py-3 text-sm",
        icon: "h-9 w-9 p-0",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "md",
    },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonStyles> {
  asChild?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button({ asChild, className, variant, size, ...rest }, ref) {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        ref={ref}
        className={cn(buttonStyles({ variant, size }), className)}
        {...rest}
      />
    );
  },
);

export { buttonStyles };
