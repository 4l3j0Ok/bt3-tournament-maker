import type { components } from "../lib/api";

export type S = components["schemas"];
export type TorneoAdmin = S["TorneoAdmin"];
export type EstadoPublico = S["EstadoPublico"];
export type Partido = S["Partido"];
export type JugadorAdmin = S["JugadorAdmin"];
export type PersonajeAdmin = S["PersonajeAdmin"];
export type Etapa = S["Etapa"];
export type EtapaAdmin = S["EtapaAdmin"];

let csrf = "";
export const ponerCsrf = (valor: string): void => {
  csrf = valor;
};

export class ErrorApi extends Error {
  constructor(
    public estado: number,
    mensaje: string,
    public datos: Record<string, unknown> = {},
  ) {
    super(mensaje);
  }
  get requiereForzar(): boolean {
    return this.estado === 409 && Boolean(this.datos.requiere_forzar);
  }
}

function mensajeDe(detalle: unknown): string {
  if (typeof detalle === "string") return detalle;
  if (Array.isArray(detalle)) {
    return detalle
      .map((d: { loc?: (string | number)[]; msg?: string }) => {
        const campo = (d.loc ?? []).filter((x) => x !== "body").join(".");
        return campo ? `${campo}: ${d.msg}` : (d.msg ?? "");
      })
      .join(" · ");
  }
  return "Algo salió mal.";
}

export async function api<T = unknown>(metodo: string, ruta: string, cuerpo?: unknown): Promise<T> {
  const cabeceras: Record<string, string> = { accept: "application/json" };
  if (metodo !== "GET") cabeceras["x-csrf-token"] = csrf;
  let body: BodyInit | undefined;
  if (cuerpo instanceof FormData) body = cuerpo;
  else if (cuerpo !== undefined) {
    cabeceras["content-type"] = "application/json";
    body = JSON.stringify(cuerpo);
  }
  let r: Response;
  try {
    r = await fetch(`/api/admin${ruta}`, { method: metodo, headers: cabeceras, body, credentials: "same-origin" });
  } catch {
    throw new ErrorApi(0, "Sin conexión con el servidor.");
  }
  if (r.status === 204) return undefined as T;
  const datos = (await r.json().catch(() => ({}))) as Record<string, unknown>;
  if (!r.ok) {
    if (r.status === 401 && ruta !== "/auth/login") window.dispatchEvent(new Event("bt3:sesion-vencida"));
    throw new ErrorApi(r.status, mensajeDe(datos.detail), datos);
  }
  return datos as T;
}

export const get = <T>(ruta: string) => api<T>("GET", ruta);
export const post = <T>(ruta: string, cuerpo?: unknown) => api<T>("POST", ruta, cuerpo ?? {});
export const patch = <T>(ruta: string, cuerpo: unknown) => api<T>("PATCH", ruta, cuerpo);
export const put = <T>(ruta: string, cuerpo: unknown) => api<T>("PUT", ruta, cuerpo);
export const del = <T>(ruta: string) => api<T>("DELETE", ruta);

export const ESTADOS: Record<string, string> = {
  borrador: "Borrador",
  inscripciones: "Inscripciones",
  en_curso: "En curso",
  finalizado: "Finalizado",
};

export const TIPOS: Record<string, string> = {
  grupos: "Fase de grupos",
  liga: "Liga",
  eliminacion: "Eliminación directa",
  doble: "Doble eliminación",
  suizo: "Sistema suizo",
};

export function fechaCorta(iso?: string | null, zona?: string): string {
  if (!iso) return "Sin fecha";
  return new Intl.DateTimeFormat("es-AR", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: zona,
  }).format(new Date(iso));
}

/** ISO → valor para <input type="datetime-local"> en la zona del torneo. */
export function aLocal(iso: string | null | undefined, zona: string): string {
  if (!iso) return "";
  const partes = new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: zona,
  }).formatToParts(new Date(iso));
  const v = (t: string) => partes.find((p) => p.type === t)?.value ?? "00";
  return `${v("year")}-${v("month")}-${v("day")}T${v("hour") === "24" ? "00" : v("hour")}:${v("minute")}`;
}

/** Valor de <input type="datetime-local"> interpretado en la zona del torneo → ISO UTC. */
export function deLocal(valor: string, zona: string): string | null {
  if (!valor) return null;
  const [fecha, hora] = valor.split("T");
  const [y, m, d] = fecha.split("-").map(Number);
  const [hh, mm] = hora.split(":").map(Number);
  const supuesto = Date.UTC(y, m - 1, d, hh, mm);
  const enZona = new Date(new Date(supuesto).toLocaleString("en-US", { timeZone: zona }));
  const enUtc = new Date(new Date(supuesto).toLocaleString("en-US", { timeZone: "UTC" }));
  return new Date(supuesto - (enZona.getTime() - enUtc.getTime())).toISOString();
}
