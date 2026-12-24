/** Acceso a la API desde el servidor de Astro. La API no se expone: todo pasa por aquí. */

export const API_URL: string = (process.env.BT3_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

const HOSTS_ADMIN: string[] = (process.env.BT3_HOSTS_ADMIN ?? "")
  .split(",")
  .map((h) => h.trim().toLowerCase())
  .filter(Boolean);

/** El contenedor público arranca con BT3_SIN_PANEL=1: nunca sirve el panel, diga lo que diga el Host. */
const SIN_PANEL: boolean = process.env.BT3_SIN_PANEL === "1";

/** Si no se configura ningún host, el panel responde en todos (solo para desarrollo). */
export function esHostAdmin(host: string | null): boolean {
  if (SIN_PANEL) return false;
  if (HOSTS_ADMIN.length === 0) return true;
  return HOSTS_ADMIN.includes((host ?? "").toLowerCase());
}

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    public detalle: string,
  ) {
    super(`API ${estado}: ${detalle}`);
  }
}

export async function api<T>(ruta: string, cabeceras: Record<string, string> = {}): Promise<T> {
  let respuesta: Response;
  try {
    respuesta = await fetch(`${API_URL}${ruta}`, { headers: { accept: "application/json", ...cabeceras } });
  } catch (error) {
    throw new ErrorApi(503, `No se pudo conectar con la API (${API_URL}): ${String(error)}`);
  }
  if (!respuesta.ok) {
    let detalle = respuesta.statusText;
    try {
      const cuerpo = (await respuesta.json()) as { detail?: unknown };
      detalle = typeof cuerpo.detail === "string" ? cuerpo.detail : JSON.stringify(cuerpo.detail);
    } catch {
      // cuerpo no JSON
    }
    throw new ErrorApi(respuesta.status, detalle);
  }
  return (await respuesta.json()) as T;
}

/**
 * Con un proxy inverso delante (bt3.alejoide.com), la IP real llega en CF-Connecting-IP (Cloudflare) o, sin él,
 * es el último valor de X-Forwarded-For. Solo se confía si BT3_PROXY_CONFIABLE=1: quien llegue directo puede falsearlas.
 */
const CONFIAR_PROXY: boolean = process.env.BT3_PROXY_CONFIABLE === "1";

const SALTAR = new Set(["host", "connection", "content-length", "transfer-encoding", "keep-alive", "upgrade"]);

/** Reenvía la petición a la API con el host real, para que la API aplique las mismas reglas. */
export async function reenviar(request: Request, ruta: string, ip: string | undefined): Promise<Response> {
  const origen = new URL(request.url);
  const destino = `${API_URL}${ruta}${origen.search}`;
  const cabeceras = new Headers();
  request.headers.forEach((valor, clave) => {
    if (!SALTAR.has(clave.toLowerCase()) && !clave.toLowerCase().startsWith("x-forwarded-")) cabeceras.set(clave, valor);
  });
  cabeceras.set("x-forwarded-host", request.headers.get("host") ?? origen.host);
  cabeceras.set("x-forwarded-proto", origen.protocol.replace(":", ""));
  const delProxy = CONFIAR_PROXY
    ? request.headers.get("cf-connecting-ip") || request.headers.get("x-forwarded-for")?.split(",").at(-1)?.trim()
    : undefined;
  const origenIp = delProxy || ip;
  if (origenIp) cabeceras.set("x-forwarded-for", origenIp);
  const conCuerpo = !["GET", "HEAD"].includes(request.method);
  let respuesta: Response;
  try {
    respuesta = await fetch(destino, {
      method: request.method,
      headers: cabeceras,
      body: conCuerpo ? await request.arrayBuffer() : undefined,
      redirect: "manual",
    });
  } catch {
    return Response.json({ detail: "La API no responde. Intenta de nuevo en unos segundos." }, { status: 503 });
  }
  const salida = new Headers();
  respuesta.headers.forEach((valor, clave) => {
    const k = clave.toLowerCase();
    if (k === "set-cookie" || SALTAR.has(k) || k === "content-encoding") return;
    salida.set(clave, valor);
  });
  for (const cookie of respuesta.headers.getSetCookie()) salida.append("set-cookie", cookie);
  return new Response(respuesta.body, { status: respuesta.status, headers: salida });
}
