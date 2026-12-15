import { defineMiddleware } from "astro:middleware";
import { esHostAdmin } from "./lib/servidor";

const PRIVADAS = ["/admin", "/api/admin"];

export const onRequest = defineMiddleware(async (context, next) => {
  const { pathname } = context.url;
  const privada = PRIVADAS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  // Solo se mira la cabecera Host, que fija el proxy. X-Forwarded-Host la podría falsear el cliente.
  if (privada && !esHostAdmin(context.request.headers.get("host"))) {
    return new Response("Not Found", { status: 404, headers: { "content-type": "text/plain" } });
  }
  const respuesta = await next();
  const h = respuesta.headers;
  h.set("X-Content-Type-Options", "nosniff");
  h.set("Referrer-Policy", "strict-origin-when-cross-origin");
  h.set("Permissions-Policy", "camera=(), microphone=(), geolocation=(), interest-cohort=()");
  if (!pathname.startsWith("/media/")) h.set("X-Frame-Options", "DENY");
  if (privada) {
    h.set("X-Robots-Tag", "noindex, nofollow");
    h.set("Cache-Control", "no-store");
  }
  return respuesta;
});
