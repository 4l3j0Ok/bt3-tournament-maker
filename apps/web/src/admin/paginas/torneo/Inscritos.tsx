import { DragDropProvider } from "@dnd-kit/react";
import { isSortable, useSortable } from "@dnd-kit/react/sortable";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { del, get, patch, post, put, type S, type TorneoAdmin } from "../../api";
import { Area, Avatar, Boton, Campo, Entrada, Insignia, Modal, Selector, useAvisos, useConfirmar } from "../../ui";
import { useAccionTorneo } from "../Torneo";

type Insc = S["InscripcionAdmin"];

function Fila({ i, indice, t, bloqueado }: { i: Insc; indice: number; t: TorneoAdmin; bloqueado: boolean }) {
  const { ref, handleRef, isDragging } = useSortable({ id: i.id, index: indice, disabled: bloqueado });
  const accion = useAccionTorneo(t.id);
  const confirmar = useConfirmar();
  const personajes = useQuery({ queryKey: ["personajes"], queryFn: () => get<S["PersonajeAdmin"][]>("/personajes") });
  const ficha = t.calculo.fichas[String(i.id)];

  async function retirar() {
    const si = await confirmar({
      titulo: i.retirado ? `Reincorporar a ${i.jugador.apodo}` : `Retirar a ${i.jugador.apodo}`,
      texto: i.retirado
        ? "Vuelve a competir en los partidos que no tienen resultado."
        : "Sus partidos pendientes pasan a W.O. para el rival. Los ya jugados se conservan.",
      si: i.retirado ? "Reincorporar" : "Retirar",
      peligro: !i.retirado,
    });
    if (si) await accion(() => patch(`/inscripciones/${i.id}`, { retirado: !i.retirado }), i.retirado ? "Reincorporado." : "Retirado.");
  }

  async function quitar() {
    if (await confirmar({ titulo: `Quitar a ${i.jugador.apodo} del torneo`, si: "Quitar", peligro: true })) {
      await accion(() => del(`/inscripciones/${i.id}`), "Inscripción quitada.");
    }
  }

  return (
    <li ref={ref} className={`insc${isDragging ? " insc--arrastrando" : ""}${i.retirado ? " insc--retirado" : ""}`}>
      <span ref={handleRef} className={`insc__semilla${bloqueado ? "" : " insc__semilla--asa"}`} title={bloqueado ? undefined : "Arrastra para cambiar la semilla"}>
        {indice + 1}
      </span>
      <Avatar nombre={i.jugador.apodo} tono={i.jugador.tono_efectivo} url={i.jugador.foto?.miniatura} tam={36} />
      <div className="insc__nombre">
        <b>{i.jugador.apodo}</b>
        <small>{ficha?.estado}</small>
      </div>
      <Selector
        value={i.personaje?.id ?? ""}
        onChange={(e) => accion(() => patch(`/inscripciones/${i.id}`, { personaje_id: e.target.value ? Number(e.target.value) : null }))}
        aria-label="Personaje"
      >
        <option value="">Sin personaje</option>
        {(personajes.data ?? []).filter((p) => p.activo || p.id === i.personaje?.id).map((p) => (
          <option key={p.id} value={p.id}>
            {p.nombre}
          </option>
        ))}
      </Selector>
      {i.retirado && <Insignia tipo="rojo">Retirado</Insignia>}
      <div className="insc__acciones">
        {bloqueado ? (
          <Boton chico variante="fantasma" onClick={retirar}>
            {i.retirado ? "Reincorporar" : "Retirar"}
          </Boton>
        ) : (
          <Boton chico variante="fantasma" className="peligro-txt" onClick={quitar}>
            Quitar
          </Boton>
        )}
      </div>
    </li>
  );
}

export default function Inscritos({ t }: { t: TorneoAdmin }) {
  const accion = useAccionTorneo(t.id);
  const avisos = useAvisos();
  const jugadores = useQuery({ queryKey: ["jugadores"], queryFn: () => get<S["JugadorAdmin"][]>("/jugadores") });
  const [orden, setOrden] = useState(t.inscripciones);
  const [busqueda, setBusqueda] = useState("");
  const [lote, setLote] = useState(false);
  const [textoLote, setTextoLote] = useState("");
  const [nuevo, setNuevo] = useState("");
  useEffect(() => setOrden(t.inscripciones), [t.inscripciones]);

  const bloqueado = Boolean(t.etapas[0]?.generada);
  const inscritos = new Set(t.inscripciones.map((i) => i.jugador.id));
  const disponibles = (jugadores.data ?? []).filter(
    (j) => !inscritos.has(j.id) && (!busqueda || j.apodo.toLowerCase().includes(busqueda.toLowerCase())),
  );
  const lleno = t.inscripciones.length >= t.cupos;

  async function inscribir(cuerpo: S["InscripcionNueva"]) {
    const ok = await accion(() => post(`/torneos/${t.id}/inscripciones`, cuerpo), "Inscrito.");
    if (ok) {
      setNuevo("");
      void jugadores.refetch();
    }
  }

  async function cargarLote() {
    try {
      const r = await post<S["LoteResultado"]>(`/torneos/${t.id}/inscripciones/lote`, { texto: textoLote });
      await accion(async () => undefined);
      void jugadores.refetch();
      avisos.ok(`${r.inscritos.length} inscritos (${r.creados.length} jugadores nuevos).`);
      if (r.omitidos.length) avisos.error(`Omitidos: ${r.omitidos.join(" · ")}`);
      setLote(false);
      setTextoLote("");
    } catch (e) {
      avisos.error(e);
    }
  }

  return (
    <div className="columnas columnas--inscritos">
      <section className="tarjeta-a">
        <header className="tarjeta-a__cab">
          <h2 className="tarjeta-a__titulo">
            Inscritos {t.inscripciones.length}/{t.cupos}
          </h2>
          {!bloqueado && t.inscripciones.length > 1 && (
            <Boton chico onClick={() => accion(() => post(`/torneos/${t.id}/semillas/mezclar`), "Semillas sorteadas.")}>
              Sortear semillas
            </Boton>
          )}
        </header>
        {bloqueado ? (
          <p className="alerta alerta--info">
            La primera etapa ya está generada: las semillas quedan fijas. Para inscribir o quitar jugadores, borra su estructura en Formato.
            Si alguien abandona, usa «Retirar».
          </p>
        ) : (
          <p className="campo__ayuda">Arrastra el número para ordenar las semillas: la 1 es la favorita. Influye en el sorteo de grupos y en el cuadro.</p>
        )}
        <DragDropProvider
          onDragEnd={(ev) => {
            if (ev.canceled || bloqueado) return;
            const { source } = ev.operation;
            if (!isSortable(source)) return;
            const { initialIndex, index } = source;
            if (initialIndex === index) return;
            const nuevo = [...orden];
            const [m] = nuevo.splice(initialIndex, 1);
            nuevo.splice(index, 0, m);
            setOrden(nuevo);
            void accion(() => put(`/torneos/${t.id}/semillas`, { ids: nuevo.map((x) => x.id) }), "Semillas actualizadas.");
          }}
        >
          <ol className="lista-insc">
            {orden.map((i, indice) => (
              <Fila key={i.id} i={i} indice={indice} t={t} bloqueado={bloqueado} />
            ))}
          </ol>
        </DragDropProvider>
        {t.inscripciones.length === 0 && <p className="cab__sub">Todavía no hay inscritos.</p>}
      </section>

      {!bloqueado && (
        <section className="tarjeta-a">
          <h2 className="tarjeta-a__titulo">Inscribir</h2>
          {lleno ? (
            <p className="alerta alerta--info">Cupos completos. Auméntalos en «Datos y textos» para sumar más.</p>
          ) : (
            <>
              <form
                className="fila-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  if (nuevo.trim()) void inscribir({ nuevo: { apodo: nuevo.trim() } });
                }}
              >
                <Campo etiqueta="Jugador nuevo">
                  <Entrada value={nuevo} onChange={(e) => setNuevo(e.target.value)} placeholder="Apodo" />
                </Campo>
                <Boton type="submit" variante="primario" disabled={!nuevo.trim()}>
                  Crear e inscribir
                </Boton>
              </form>
              <Boton chico variante="fantasma" onClick={() => setLote(true)}>
                Pegar una lista…
              </Boton>
              <h3 className="sub-a">Del catálogo</h3>
              <Entrada placeholder="Buscar" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
              <div className="chips-j">
                {disponibles.map((j) => (
                  <button key={j.id} type="button" className="chip-j" onClick={() => inscribir({ jugador_id: j.id })}>
                    <Avatar nombre={j.apodo} tono={j.tono_efectivo} url={j.foto?.miniatura} tam={24} />
                    {j.apodo} <span aria-hidden="true">+</span>
                  </button>
                ))}
                {disponibles.length === 0 && <span className="cab__sub">No hay más jugadores en el catálogo.</span>}
              </div>
            </>
          )}
        </section>
      )}

      <Modal abierto={lote} titulo="Inscribir una lista" onCerrar={() => setLote(false)}>
        <Campo
          etiqueta="Un jugador por línea"
          ayuda="Formato: «Apodo» o «Apodo, Personaje». Reutiliza a los que ya existen en el catálogo y crea el resto."
          ancho
        >
          <Area value={textoLote} onChange={(e) => setTextoLote(e.target.value)} rows={10} placeholder={"Zenkai, Goku\nKaioken, Vegeta\nNimbus"} />
        </Campo>
        <div className="acciones acciones--fin">
          <Boton onClick={() => setLote(false)}>Cancelar</Boton>
          <Boton variante="primario" onClick={cargarLote} disabled={!textoLote.trim()}>
            Inscribir
          </Boton>
        </div>
      </Modal>
    </div>
  );
}
