import { useQuery } from "@tanstack/react-query";
import { Search, RotateCcw, Plus, Minus, ChevronLeft, ChevronRight, Inbox } from "lucide-react";
import { useState, type ReactNode } from "react";
import { api, useAuth } from "../../services/session";
export { formatDate as date } from "../../services/format";
export function useResource<T>(path: string, enabled = true, interval = 0) {
  const { user } = useAuth();
  return useQuery({
    queryKey: ["intelligence", user?.id, path],
    queryFn: () => api<T>(path),
    enabled,
    retry: false,
    gcTime: 0,
    refetchInterval: interval || false,
  });
}
export function Heading({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle: string;
  children?: ReactNode;
}) {
  return (
    <div className="overview-title">
      <div>
        <h1>{title}</h1>
        <p className="sub">{subtitle}</p>
      </div>
      {children}
    </div>
  );
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="quiet">
      <Inbox size={22} />
      {children}
    </div>
  );
}
export function SearchBox({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (s: string) => void;
  placeholder: string;
}) {
  return (
    <label className="find12">
      <Search size={16} />
      <input
        maxLength={120}
        aria-label={placeholder}
        placeholder={placeholder}
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}
export function Tools({
  zoom,
  pan,
  reset,
  atStart = false,
  atEnd = false,
}: {
  zoom: (dir: number) => void;
  pan: (dir: number) => void;
  reset: () => void;
  atStart?: boolean;
  atEnd?: boolean;
}) {
  return (
    <div className="tools12">
      {(
        [
          ["Pan left", ChevronLeft, () => pan(-1), atStart],
          ["Zoom out", Minus, () => zoom(-1), false],
          ["Reset view", RotateCcw, reset, false],
          ["Zoom in", Plus, () => zoom(1), false],
          ["Pan right", ChevronRight, () => pan(1), atEnd],
        ] as const
      ).map(([name, Icon, fn, disabled]) => (
        <button
          type="button"
          title={name}
          aria-label={name}
          key={name}
          onClick={fn}
          disabled={disabled}
        >
          <Icon size={16} />
        </button>
      ))}
    </div>
  );
}
export function useWindowRange(length: number, initial: number, min = 4) {
  const [range, set] = useState({ length: initial, offset: 0 });
  const size = Math.min(length, range.length);
  const end = Math.max(size, length - range.offset),
    start = end - size;
  function pan(dir: number) {
    set({
      length: size,
      offset: Math.min(length - size, Math.max(0, length - end - dir * Math.ceil(size / 3))),
    });
  }
  function zoom(dir: number) {
    set({
      length: Math.min(length, Math.max(min, size - dir * Math.max(1, Math.round(size / 4)))),
      offset: length - end,
    });
  }
  return {
    start,
    end,
    controls: {
      pan,
      zoom,
      atStart: !start,
      atEnd: end === length,
      reset: () => set({ length: initial, offset: 0 }),
    },
  };
}
