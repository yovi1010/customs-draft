import type { LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "./Button.module.css";
import { cx } from "./cx";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger-ghost";
export type ButtonSize = "sm" | "md";

type Common = Omit<ButtonHTMLAttributes<HTMLButtonElement>, "style" | "className" | "children"> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
};
type WithText = Common & { children: ReactNode; icon?: LucideIcon };
/** Icon-only buttons must name themselves (DESIGN.md §6). */
type IconOnly = Common & { children?: never; icon: LucideIcon; "aria-label": string };

export type ButtonProps = WithText | IconOnly;

export function Button({
  variant = "secondary",
  size = "md",
  icon: Icon,
  children,
  type = "button",
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cx(styles.button, styles[variant], styles[size], !children && styles.iconOnly)}
      {...rest}
    >
      {Icon && <Icon aria-hidden size={16} />}
      {children}
    </button>
  );
}
