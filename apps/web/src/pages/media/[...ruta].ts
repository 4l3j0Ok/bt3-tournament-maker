import type { APIRoute } from "astro";
import { reenviar } from "../../lib/servidor";

export const GET: APIRoute = ({ request, params, clientAddress }) =>
  reenviar(request, `/media/${params.ruta ?? ""}`, clientAddress);
