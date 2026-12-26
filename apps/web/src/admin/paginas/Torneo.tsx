import { useQuery, useQueryClient } from "@tanstack/react-query";
import { NavLink, Route, Routes, useNavigate, useParams } from "react-router";
import { ESTADOS, del, get, post, type S, type TorneoAdmin } from "../api";
import { Boton, Cargando, Insignia, copiar, useAvisos, useConfirmar } from "../ui";
import Resumen from "./torneo/Resumen";
import Datos from "./torneo/Datos";
import Formato from "./torneo/Formato";
import Inscritos from "./torneo/Inscritos";
import Partidos from "./torneo/Partidos";
import Compartir from "./torneo/Compartir";
import Invitaciones from "./torneo/Invitaciones";
import Solicitudes from "./torneo/Solicitudes";

export function useTorneo(id: number) {
  return useQuery({ queryKey: ["torneo", id], queryFn: () => get<TorneoAdmin>(`/torneos/${id}`) });
}

/** Ejecuta una llamada que devuelve el torneo actualizado y lo deja en la caché. */
export function useAccionTorneo(id: number) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  return async (hacer: () => Promise<TorneoAdmin | unknown>, mensaje?: string): Promise<boolean> => {
    try {
      const r = await hacer();
      if (r && typeof r === "object" && "etapas" in r && "inscripciones" in r) {
        qc.setQueryData(["torneo", id], r);
        const aviso = (r as { aviso?: string }).aviso;
        if (aviso) avisos.info(aviso);
      } else {
        await qc.invalidateQueries({ queryKey: ["torneo", id] });
      }
      void qc.invalidateQueries({ queryKey: ["torneos"] });
      void qc.invalidateQueries({ queryKey: ["panel"] });
      if (mensaje) avisos.ok(mensaje);
      return true;
    } catch (e) {
      avisos.error(e);
      return false;
    }
  };
}

const SIGUIENTE: Record<string, [string, string][]> = {
  borrador: [
    ["inscripciones", "Abrir inscripciones"],
    ["en_curso", "Empezar torneo"],
  ],
  inscripciones: [
    ["en_curso", "Empezar torneo"],
    ["borrador", "Volver a borrador"],
  ],
  en_curso: [
    ["finalizado", "Finalizar"],
    ["inscripciones", "Volver a inscripciones"],
  ],
  finalizado: [["en_curso", "Reabrir"]],
};

export default function Torneo() {
  const id = Number(useParams().id);
  const q = useTorneo(id);
  const accion = useAccionTorneo(id);
  const confirmar = useConfirmar();
  const avisos = useAvisos();
  const navegar = useNavigate();
  const qc = useQueryClient();

  if (q.isPending) return <Cargando />;
  if (q.isError) return <p className="error-a">{q.error.message}</p>;
  const t = q.data;
  const c = t.calculo;

  async function cambiarEstado(estado: string, texto: string) {
    if (estado === "finalizado" && c.campeon == null) {
      const si = await confirmar({ titulo: "Todavía no hay campeón", texto: "¿Finalizar el torneo igual?", si: "Finalizar" });
      if (!si) return;
    }
    await accion(() => post(`/torneos/${id}/estado`, { estado }), `${texto}: hecho.`);
  }

  async function vistaPrevia() {
    try {
      const { texto } = await post<S["Mensaje"]>(`/torneos/${id}/vista-previa`);
      const url = `${location.origin}/torneos/${t.slug}?previa=${texto}`;
      await copiar(url);
      avisos.ok("Enlace de vista previa copiado.");
      window.open(url, "_blank", "noopener");
      void qc.invalidateQueries({ queryKey: ["torneo", id] });
    } catch (e) {
      avisos.error(e);
    }
  }

  async function duplicar() {
    const conInscritos = await confirmar({
      titulo: "Duplicar torneo",
      texto: "Se copia el formato, los textos y la portada en un borrador nuevo. ¿Copiar también a los inscritos?",
      si: "Con inscritos",
    });
    try {
      const nuevo = await post<TorneoAdmin>(`/torneos/${id}/duplicar`, { con_inscritos: conInscritos });
      void qc.invalidateQueries({ queryKey: ["torneos"] });
      avisos.ok("Torneo duplicado.");
      navegar(`/torneos/${nuevo.id}`);
    } catch (e) {
      avisos.error(e);
    }
  }

  async function borrar() {
    const si = await confirmar({
      titulo: `Borrar «${t.titulo}»`,
      texto: "Se borran sus etapas, partidos e inscripciones (los jugadores quedan en el catálogo). Antes se guarda un respaldo.",
      si: "Borrar torneo",
      peligro: true,
    });
    if (!si) return;
    try {
      await del(`/torneos/${id}`);
      void qc.invalidateQueries({ queryKey: ["torneos"] });
      avisos.ok("Torneo borrado.");
      navegar("/torneos");
    } catch (e) {
      avisos.error(e);
    }
  }

  const publico = t.es_actual ? "/" : `/torneos/${t.slug}`;
  const pestanas: [string, string, number?][] = [
    ["", "Resumen"],
    ["datos", "Datos y textos"],
    ["formato", "Formato", t.etapas.length],
    ["inscritos", "Inscritos", t.inscripciones.length],
    ["partidos", "Partidos", c.invalidos.length || undefined],
    ["invitaciones", "Invitaciones"],
    ["solicitudes", "Solicitudes"],
    ["compartir", "Compartir"],
  ];

  return (
    <div className="pagina-a">
      <header className="cab cab--torneo">
        <div>
          <p className="cab__sub">
            <Insignia tipo={t.estado === "en_curso" ? "verde" : t.estado === "finalizado" ? "oro" : t.estado === "inscripciones" ? "azul" : "gris"}>
              {ESTADOS[t.estado]}
            </Insignia>{" "}
            {t.es_actual && <Insignia tipo="ki">Torneo actual</Insignia>} {c.fase_texto}
          </p>
          <h1>{t.titulo}</h1>
        </div>
        <div className="acciones">
          {SIGUIENTE[t.estado].map(([estado, texto], i) => (
            <Boton key={estado} variante={i === 0 ? "primario" : "normal"} onClick={() => cambiarEstado(estado, texto)}>
              {texto}
            </Boton>
          ))}
          {t.estado !== "borrador" &&
            (t.es_actual ? (
              <Boton onClick={() => accion(() => del(`/torneos/${id}/actual`), "Ya no es el torneo actual.")}>Quitar de portada</Boton>
            ) : (
              <Boton onClick={() => accion(() => post(`/torneos/${id}/actual`), "Ahora es el torneo de la portada.")}>
                Mostrar en portada
              </Boton>
            ))}
          {t.estado === "borrador" ? (
            <Boton onClick={vistaPrevia}>Vista previa</Boton>
          ) : (
            <a className="b b--normal" href={publico} target="_blank" rel="noopener">
              Ver público ↗
            </a>
          )}
          <details className="mas">
            <summary className="b b--fantasma">Más</summary>
            <div className="mas__menu">
              <button type="button" onClick={duplicar}>
                Duplicar
              </button>
              <a href={`/api/admin/torneos/${id}/exportar`} download>
                Exportar JSON
              </a>
              <button type="button" className="peligro" onClick={borrar}>
                Borrar torneo
              </button>
            </div>
          </details>
        </div>
      </header>

      <nav className="pestanas" aria-label="Secciones del torneo">
        {pestanas.map(([ruta, texto, n]) => (
          <NavLink key={ruta} to={ruta ? `/torneos/${id}/${ruta}` : `/torneos/${id}`} end>
            {texto}
            {n ? <span className="pestanas__n">{n}</span> : null}
          </NavLink>
        ))}
      </nav>

      <Routes>
        <Route index element={<Resumen t={t} />} />
        <Route path="datos" element={<Datos t={t} />} />
        <Route path="formato" element={<Formato t={t} />} />
        <Route path="inscritos" element={<Inscritos t={t} />} />
        <Route path="partidos" element={<Partidos t={t} />} />
        <Route path="invitaciones" element={<Invitaciones t={t} />} />
        <Route path="solicitudes" element={<Solicitudes t={t} />} />
        <Route path="compartir" element={<Compartir t={t} />} />
      </Routes>
    </div>
  );
}
