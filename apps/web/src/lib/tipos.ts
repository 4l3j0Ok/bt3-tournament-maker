import type { components } from "./api";

export type Esquemas = components["schemas"];
export type Estado = Esquemas["EstadoPublico"];
export type Participante = Esquemas["Participante"];
export type Partido = Esquemas["Partido"];
export type Etapa = Esquemas["Etapa"];
export type Lado = Esquemas["Lado"];
export type Ficha = Esquemas["Ficha"];
export type Fila = Esquemas["Fila"];
export type Imagen = Esquemas["Imagen"];
export type TorneoResumen = Esquemas["TorneoResumen"];
export type JugadorBreve = Esquemas["JugadorBreve"];
export type Sitio = Esquemas["Sitio"];

export interface Vista {
  e: Estado;
  zona: string;
  jug: (id?: number | null) => Participante | undefined;
  partido: (id: number) => Partido;
  ficha: (id: number) => Ficha;
  /** Ancla de la sección de cada etapa. */
  ancla: (etapa: Etapa) => string;
  /** Prefijo de rutas del torneo (/ o /torneos/slug). */
  base: string;
}

export function crearVista(e: Estado, base: string): Vista {
  const jugadores = new Map(e.participantes.map((p) => [p.id, p]));
  const partidos = new Map(e.partidos.map((p) => [p.id, p]));
  return {
    e,
    zona: e.torneo.zona_horaria,
    base,
    jug: (id) => (id == null ? undefined : jugadores.get(id)),
    partido: (id) => partidos.get(id) as Partido,
    ficha: (id) => e.fichas[String(id)] as Ficha,
    ancla: (etapa) => `etapa-${etapa.id}`,
  };
}

export const NOMBRE_CORTO: Record<string, string> = {
  grupos: "Grupos",
  liga: "Liga",
  eliminacion: "Llaves",
  doble: "Llaves",
  suizo: "Suizo",
};
