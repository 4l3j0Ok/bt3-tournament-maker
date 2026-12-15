import type { APIRoute } from "astro";
import { reenviar } from "../../lib/servidor";

export const ALL: APIRoute = ({ request, params, clientAddress }) =>
  reenviar(request, `/api/${params.ruta ?? ""}`, clientAddress);
