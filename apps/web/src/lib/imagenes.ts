import type { ImageMetadata } from "astro";

const todas = import.meta.glob<{ default: ImageMetadata }>(
  "../assets/img/*.{png,jpg,jpeg,webp}",
  { eager: true },
);

export function imagen(nombre: string): ImageMetadata | undefined {
  const entrada = Object.entries(todas).find(([ruta]) =>
    (ruta.split("/").pop() ?? "").startsWith(`${nombre}.`),
  );
  return entrada?.[1].default;
}
