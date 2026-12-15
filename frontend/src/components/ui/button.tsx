import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";

// Adapted from the shadcn/ui Radix button using the application's design tokens.
const buttonVariants = cva(
  "button inline-flex items-center justify-center gap-2 text-center",
  {
    variants: {
      variant: {
        primary: "button-primary",
        outline: "button-outline",
        ghost: "button-ghost",
      },
      size: { default: "", small: "button-small", icon: "button-icon" },
    },
    defaultVariants: { variant: "primary", size: "default" },
  },
);

type ButtonProps = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { asChild?: boolean };

export function Button({
  asChild = false,
  className,
  variant = "primary",
  size = "default",
  type = "button",
  ...props
}: ButtonProps) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      data-slot="button"
      data-variant={variant}
      data-size={size}
      type={asChild ? undefined : type}
      className={buttonVariants({ variant, size, className })}
      {...props}
    />
  );
}
