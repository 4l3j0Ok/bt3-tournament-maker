// @ts-check
import { defineConfig, fontProviders } from "astro/config";
import node from "@astrojs/node";
import react from "@astrojs/react";

// https://astro.build/config
export default defineConfig({
  output: "server",
  adapter: node({ mode: "standalone" }),
  integrations: [react()],
  server: {
    host: "0.0.0.0",
    port: 4321,
    allowedHosts: ["asus-prime.netbird.internal", "localhost"],
  },
  security: {
    // La web solo reenvía /api y la API ya verifica Origin y token CSRF. El chequeo de Astro no conoce el host
    // real detrás del proxy y rechazaba los DELETE y las subidas de imágenes.
    checkOrigin: false,
  },
  fonts: [
    {
      name: "Barlow Condensed",
      cssVariable: "--font-display",
      provider: fontProviders.fontsource(),
      weights: [500, 600, 700, 800, 900],
      styles: ["normal", "italic"],
      subsets: ["latin", "latin-ext"],
      fallbacks: ["Arial Narrow", "sans-serif"],
    },
    {
      name: "Barlow",
      cssVariable: "--font-body",
      provider: fontProviders.fontsource(),
      weights: [400, 500, 600, 700],
      styles: ["normal"],
      subsets: ["latin", "latin-ext"],
      fallbacks: ["Arial", "sans-serif"],
    },
  ],
});
