import { forwardRef, type ComponentPropsWithoutRef } from "react";
type Color = "lavender" | "yellow" | "cyan" | "pink" | "white" | "black" | "danger";
type Tone = "neutral" | "pass" | "pending" | "risk" | "info";
export const Button = forwardRef<
  HTMLButtonElement,
  ComponentPropsWithoutRef<"button"> & { variant?: Color }
>(({ variant = "lavender", className = "", type = "button", ...attrs }, ref) => (
  <button {...attrs} ref={ref} type={type} className={"btn " + className} data-color={variant} />
));
export function Card({
  className = "",
  bar = false,
  ...attrs
}: ComponentPropsWithoutRef<"section"> & { bar?: boolean }) {
  return <section {...attrs} className={"nb-card " + className} data-bar={bar || undefined} />;
}
export function Badge({
  tone = "neutral",
  className = "",
  ...attrs
}: ComponentPropsWithoutRef<"span"> & { tone?: Tone }) {
  return <span {...attrs} className={"nb-badge " + className} data-tone={tone} />;
}
export { Badge as StatusPill };
export const Input = forwardRef<HTMLInputElement, ComponentPropsWithoutRef<"input">>(
  (props, ref) => <input {...props} ref={ref} />,
);
export const Checkbox = forwardRef<HTMLInputElement, ComponentPropsWithoutRef<"input">>(
  (props, ref) => <input {...props} ref={ref} type="checkbox" />,
);
export const Slider = forwardRef<HTMLInputElement, ComponentPropsWithoutRef<"input">>(
  (props, ref) => <input {...props} ref={ref} type="range" />,
);
export const Select = forwardRef<HTMLSelectElement, ComponentPropsWithoutRef<"select">>(
  (props, ref) => <select {...props} ref={ref} />,
);
export const Textarea = forwardRef<HTMLTextAreaElement, ComponentPropsWithoutRef<"textarea">>(
  (props, ref) => <textarea {...props} ref={ref} />,
);
export const Modal = forwardRef<HTMLDialogElement, ComponentPropsWithoutRef<"dialog">>(
  ({ className = "", ...props }, ref) => (
    <dialog {...props} ref={ref} className={"nb-modal " + className} />
  ),
);
export const Drawer = forwardRef<HTMLDialogElement, ComponentPropsWithoutRef<"dialog">>(
  ({ className = "", ...props }, ref) => (
    <Modal {...props} ref={ref} className={"inspector12 " + className} />
  ),
);
export function Table({ headers, children }: { headers: string[]; children: React.ReactNode }) {
  return (
    <div className="scroll15" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
export function Tabs({
  items,
  value,
  change,
}: {
  items: string[];
  value: string;
  change: (value: string) => void;
}) {
  return (
    <div className="tabs16">
      {items.map((x) => (
        <button type="button" key={x} aria-pressed={x === value} onClick={() => change(x)}>
          {x}
        </button>
      ))}
    </div>
  );
}
