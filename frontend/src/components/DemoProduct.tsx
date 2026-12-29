import { useState } from "react";

const catalog = [
  ["EchoForge Pro X1", "headset"],
  ["KeyCraft 75%", "keyboard"],
  ["PulseCast USB-C", "microphone"],
  ["AeroDesk Ergonomic", "chair"],
  ["NovaTrack Fitness", "watch"],
  ["LumaBar Pro", "light"],
];

export function demoPhoto(name?: string | null) {
  if (import.meta.env.VITE_DEMO_MODE !== "true") return;
  const match = catalog.find(([prefix]) => name?.startsWith(prefix));
  return match && "/demo-products/" + match[1] + ".jpg";
}

export default function DemoProduct({ name }: { name?: string | null }) {
  const src = demoPhoto(name);
  const [failed, fail] = useState("");
  if (!src || src === failed) return null;
  return (
    <figure className="my-3 w-full">
      <img
        src={src}
        alt={name ?? ""}
        className="h-44 w-full border-2 border-black object-cover"
        onError={() => fail(src)}
      />
      <figcaption className="mt-1 text-xs font-bold">
        Demo illustration · No real certification
      </figcaption>
    </figure>
  );
}
