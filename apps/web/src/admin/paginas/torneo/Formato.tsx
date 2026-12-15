import { DragDropProvider } from "@dnd-kit/react";
import { isSortable, useSortable } from "@dnd-kit/react/sortable";
import { useRef, useState } from "react";
import { TIPOS, del, patch, post, put, type EtapaAdmin, type S, type TorneoAdmin } from "../../api";
import { Area, Boton, Campo, Entrada, Insignia, Interruptor, Selector, useAvisos, useConForzar, useConfirmar } from "../../ui";
import { useAccionTorneo } from "../Torneo";

type Cfg = Record<string, unknown>;

const DESEMPATES: [string, string[]][] = [
  ["Puntos › diferencia › juegos a favor", ["pts", "dif", "jf"]],
  ["Puntos › enfrentamiento directo › diferencia", ["pts", "h2h", "dif", "jf"]],
  ["Puntos › victorias › diferencia", ["pts", "g", "dif", "jf"]],
];
const DESEMPATES_SUIZO: [string, string[]][] = [
  ["Puntos › Buchholz › diferencia", ["pts", "buchholz", "dif", "jf"]],
  ["Puntos › diferencia › Buchholz", ["pts", "dif", "buchholz", "jf"]],
  ["Puntos › enfrentamiento directo › Buchholz", ["pts", "h2h", "buchholz", "dif"]],
];

function MejorDe({ valor, onCambio, vacio }: { valor: number | null; onCambio: (v: number | null) => void; vacio?: string }) {
  return (
    <Selector value={valor ?? ""} onChange={(e) => onCambio(e.target.value ? Number(e.target.value) : null)}>
      {vacio && <option value="">{vacio}</option>}
      {[1, 3, 5, 7].map((n) => (
        <option key={n} value={n}>
          Al mejor de {n}
        </option>
      ))}
    </Selector>
  );
}

function Numero({ valor, onCambio, min = 0, max = 64 }: { valor: number; onCambio: (v: number) => void; min?: number; max?: number }) {
  return <Entrada type="number" min={min} max={max} value={valor} onChange={(e) => onCambio(Number(e.target.value))} />;
}

function ConfigEtapa({ tipo, cfg, set, primera }: { tipo: string; cfg: Cfg; set: (c: Cfg) => void; primera: boolean }) {
  const v = (k: string) => cfg[k] as never;
  const c = (k: string) => (x: unknown) => set({ ...cfg, [k]: x });
  const desempates = tipo === "suizo" ? DESEMPATES_SUIZO : DESEMPATES;
  const actualDes = JSON.stringify(cfg.desempate);
  return (
    <div className="rejilla">
      {tipo === "grupos" && (
        <>
          <Campo etiqueta="Cantidad de grupos">
            <Numero valor={v("grupos")} onCambio={c("grupos")} min={1} max={16} />
          </Campo>
          <Campo etiqueta="Pasan por grupo" ayuda="0 = todos.">
            <Numero valor={v("avanzan")} onCambio={c("avanzan")} />
          </Campo>
          <Campo etiqueta="Sorteo" ayuda={primera ? "Bombos: las mejores semillas quedan en grupos distintos." : "Con los clasificados de la etapa anterior."}>
            <Selector value={v("sorteo")} onChange={(e) => c("sorteo")(e.target.value)}>
              <option value="bombos">Por bombos (semillas)</option>
              <option value="aleatorio">Aleatorio</option>
              <option value="manual">Manual (arrastrar después)</option>
            </Selector>
          </Campo>
        </>
      )}
      {(tipo === "liga" || tipo === "suizo") && (
        <Campo etiqueta="Pasan a la siguiente etapa" ayuda="0 = todos (o ninguna siguiente).">
          <Numero valor={v("avanzan")} onCambio={c("avanzan")} />
        </Campo>
      )}
      {tipo === "suizo" && (
        <Campo etiqueta="Rondas" ayuda="Vacío = automático (log₂ de jugadores).">
          <Entrada type="number" min={1} max={20} value={(v("rondas") as number | null) ?? ""} onChange={(e) => c("rondas")(e.target.value ? Number(e.target.value) : null)} />
        </Campo>
      )}
      <Campo etiqueta={tipo === "eliminacion" || tipo === "doble" ? "Rondas" : "Partidos"}>
        <MejorDe valor={v("mejor_de")} onCambio={(x) => c("mejor_de")(x ?? 3)} />
      </Campo>
      {tipo === "eliminacion" && (
        <Campo etiqueta="Semifinales">
          <MejorDe valor={v("mejor_de_semis")} onCambio={c("mejor_de_semis")} vacio="Igual que las rondas" />
        </Campo>
      )}
      {(tipo === "eliminacion" || tipo === "doble") && (
        <>
          <Campo etiqueta={tipo === "doble" ? "Gran final" : "Final"}>
            <MejorDe valor={v("mejor_de_final")} onCambio={(x) => c("mejor_de_final")(x ?? 5)} />
          </Campo>
          <Campo etiqueta="Siembra">
            <Selector value={v("siembra")} onChange={(e) => c("siembra")(e.target.value)}>
              <option value="estandar">Por semilla (1 vs último)</option>
              {tipo === "eliminacion" && !primera && <option value="cruzado">Cruce de grupos (1.º A vs 2.º B)</option>}
              <option value="aleatoria">Sorteo aleatorio</option>
            </Selector>
          </Campo>
        </>
      )}
      {(tipo === "grupos" || tipo === "liga" || tipo === "suizo") && (
        <>
          <Campo etiqueta="Puntos por victoria">
            <Numero valor={v("puntos_victoria")} onCambio={c("puntos_victoria")} max={10} />
          </Campo>
          {tipo === "suizo" && (
            <Campo etiqueta="Puntos por descanso (bye)">
              <Numero valor={v("puntos_bye")} onCambio={c("puntos_bye")} max={10} />
            </Campo>
          )}
          <Campo etiqueta="Desempate">
            <Selector
              value={desempates.find(([, d]) => JSON.stringify(d) === actualDes)?.[0] ?? "otro"}
              onChange={(e) => {
                const d = desempates.find(([n]) => n === e.target.value);
                if (d) c("desempate")(d[1]);
              }}
            >
              {desempates.map(([n]) => (
                <option key={n}>{n}</option>
              ))}
              {!desempates.some(([, d]) => JSON.stringify(d) === actualDes) && <option value="otro">Personalizado</option>}
            </Selector>
          </Campo>
        </>
      )}
      <div className="campo campo--ancho interruptores">
        {(tipo === "grupos" || tipo === "liga") && <Interruptor etiqueta="Ida y vuelta" valor={Boolean(cfg.ida_vuelta)} onCambio={c("ida_vuelta")} />}
        {tipo === "eliminacion" && <Interruptor etiqueta="Partido por el tercer puesto" valor={Boolean(cfg.tercer_puesto)} onCambio={c("tercer_puesto")} />}
        {tipo === "doble" && (
          <Interruptor etiqueta="Reinicio de la gran final si gana el de perdedores" valor={Boolean(cfg.reinicio)} onCambio={c("reinicio")} />
        )}
      </div>
    </div>
  );
}

function TarjetaEtapa({ t, e, indice }: { t: TorneoAdmin; e: EtapaAdmin; indice: number }) {
  const accion = useAccionTorneo(t.id);
  const conForzar = useConForzar();
  const confirmar = useConfirmar();
  const avisos = useAvisos();
  const calc = t.calculo.etapas.find((x) => x.id === e.id);
  const [nombre, setNombre] = useState(e.nombre);
  const [descripcion, setDescripcion] = useState(e.descripcion ?? "");
  const [cfg, setCfg] = useState<Cfg>(e.config);
  const [abierta, setAbierta] = useState(!e.generada);
  const [ocupado, setOcupado] = useState(false);
  const previa = t.etapas[indice - 1];
  const cambiada = nombre !== e.nombre || descripcion !== (e.descripcion ?? "") || JSON.stringify(cfg) !== JSON.stringify(e.config);

  async function guardar() {
    setOcupado(true);
    await accion(() => patch(`/etapas/${e.id}`, { nombre, descripcion: descripcion || null, config: cfg }), "Etapa guardada.");
    setOcupado(false);
  }

  async function generar() {
    if (cambiada) await guardar();
    setOcupado(true);
    try {
      const r = await conForzar(
        (forzar) => post<S["Generado"]>(`/etapas/${e.id}/generar`, { forzar }),
        e.generada ? "Regenerar" : "Generar",
      );
      if (r) {
        await accion(async () => undefined, `${e.generada ? "Regenerada" : "Generada"}: ${r.partidos} partidos${r.grupos ? ` en ${r.grupos} grupos` : ""}.`);
        r.avisos.forEach((a) => avisos.info(a));
        setAbierta(false);
      }
    } catch (err) {
      avisos.error(err);
    } finally {
      setOcupado(false);
    }
  }

  async function vaciar() {
    const r = await conForzar((forzar) => post(`/etapas/${e.id}/vaciar?forzar=${forzar}`), "Borrar la estructura").catch((x) => avisos.error(x));
    if (r) await accion(async () => r, "Estructura borrada.");
  }

  async function borrar() {
    if (!(await confirmar({ titulo: `Quitar «${e.nombre}»`, si: "Quitar etapa", peligro: true }))) return;
    const r = await conForzar((forzar) => del(`/etapas/${e.id}?forzar=${forzar}`), "Quitar la etapa").catch((x) => avisos.error(x));
    if (r) await accion(async () => r, "Etapa quitada.");
  }

  return (
    <section className="tarjeta-a etapa-a">
      <header className="etapa-a__cab">
        <span className="etapa-a__num">{indice + 1}</span>
        <div>
          <h2>{e.nombre}</h2>
          <p className="cab__sub">
            {TIPOS[e.tipo]} · {e.generada ? `${calc?.total ?? 0} partidos` : "sin generar"}
            {e.resultados > 0 && ` · ${e.resultados} resultados`}
          </p>
        </div>
        <Insignia tipo={calc?.estado === "completa" ? "verde" : e.generada ? "azul" : "gris"}>
          {calc?.estado === "completa" ? "Completa" : e.generada ? "Generada" : "Sin generar"}
        </Insignia>
        <Boton chico variante="fantasma" onClick={() => setAbierta(!abierta)}>
          {abierta ? "Cerrar" : "Configurar"}
        </Boton>
      </header>

      {calc?.aviso && <p className="alerta alerta--info">{calc.aviso}</p>}

      {abierta && (
        <div className="etapa-a__cuerpo">
          <div className="rejilla">
            <Campo etiqueta="Nombre (título de la sección)">
              <Entrada value={nombre} onChange={(x) => setNombre(x.target.value)} />
            </Campo>
            <Campo etiqueta="Introducción" ayuda="Vacío = se describe sola a partir de la configuración." ancho>
              <Area value={descripcion} onChange={(x) => setDescripcion(x.target.value)} rows={2} />
            </Campo>
          </div>
          <ConfigEtapa tipo={e.tipo} cfg={cfg} set={setCfg} primera={indice === 0} />
          {e.generada && cambiada && <p className="alerta alerta--info">Si cambiaste la estructura (grupos, siembra, rondas…), regenera para aplicarla.</p>}
        </div>
      )}

      <div className="acciones">
        {abierta && cambiada && (
          <Boton variante="normal" cargando={ocupado} onClick={guardar}>
            Guardar
          </Boton>
        )}
        <Boton
          variante={e.generada ? "normal" : "primario"}
          cargando={ocupado}
          onClick={generar}
          disabled={Boolean(previa && !previa.generada)}
          title={previa && !previa.generada ? "Primero genera la etapa anterior" : undefined}
        >
          {e.generada ? (e.tipo === "grupos" ? "Volver a sortear" : "Regenerar") : e.tipo === "grupos" ? "Sortear grupos" : "Generar"}
        </Boton>
        {e.tipo === "suizo" && calc?.puede_generar_ronda && (
          <Boton variante="primario" onClick={() => accion(() => post(`/etapas/${e.id}/ronda`), "Ronda emparejada.")}>
            Emparejar ronda {(calc.rondas_generadas ?? 0) + 1} de {calc.rondas_totales}
          </Boton>
        )}
        {e.generada && (
          <Boton variante="fantasma" onClick={vaciar}>
            Borrar estructura
          </Boton>
        )}
        <Boton variante="fantasma" className="peligro-txt" onClick={borrar}>
          Quitar etapa
        </Boton>
      </div>

      {e.generada && (e.tipo === "grupos" || e.tipo === "liga") && e.grupos.length > 1 && <EditorGrupos t={t} e={e} />}
    </section>
  );
}

function Miembro({ id, index, grupo, nombre }: { id: string; index: number; grupo: string; nombre: string }) {
  const { ref, isDragging } = useSortable({ id, index, group: grupo, type: "miembro", accept: "miembro" });
  return (
    <li ref={ref} className={`miembro${isDragging ? " miembro--arrastrando" : ""}`}>
      <span aria-hidden="true">⠿</span> {nombre}
    </li>
  );
}

function EditorGrupos({ t, e }: { t: TorneoAdmin; e: EtapaAdmin }) {
  const accion = useAccionTorneo(t.id);
  const conForzar = useConForzar();
  const avisos = useAvisos();
  const clave = e.orden === 1 ? "i" : "s";
  const nombres = new Map(t.inscripciones.map((i) => [i.id, i.jugador.apodo]));
  const entrantes = t.calculo.etapas.find((x) => x.id === e.id)?.entrantes ?? [];
  const nombreDe = (n: number) =>
    clave === "i" ? (nombres.get(n) ?? `#${n}`) : `Semilla ${n}${entrantes[n - 1] ? ` · ${t.calculo.participantes.find((p) => p.id === entrantes[n - 1])?.nombre}` : ""}`;
  const inicial = () =>
    Object.fromEntries(e.grupos.map((g) => [g.nombre, g.miembros.map((m) => String(m[clave] as number))])) as Record<string, string[]>;
  const [grupos, setGrupos] = useState<Record<string, string[]>>(inicial);
  const foto = useRef(structuredClone(grupos));
  const cambiado = JSON.stringify(grupos) !== JSON.stringify(inicial());

  async function guardar() {
    const cuerpo = (forzar: boolean) =>
      put(`/etapas/${e.id}/grupos`, {
        forzar,
        grupos: Object.entries(grupos).map(([nombre, ids]) => ({ nombre, miembros: ids.map(Number) })),
      });
    try {
      const r = await conForzar(cuerpo, "Mover jugadores");
      if (r) await accion(async () => r, "Grupos guardados y partidos rehechos.");
    } catch (x) {
      avisos.error(x);
    }
  }

  return (
    <div className="editor-grupos">
      <h3>Grupos · arrastra para mover jugadores</h3>
      <DragDropProvider
        onDragStart={() => {
          foto.current = structuredClone(grupos);
        }}
        onDragEnd={(ev) => {
          if (ev.canceled) {
            setGrupos(foto.current);
            return;
          }
          const { source } = ev.operation;
          if (!isSortable(source)) return;
          const { initialIndex, index, initialGroup, group } = source;
          if (initialGroup == null || group == null) return;
          setGrupos((x) => {
            const desde = [...x[initialGroup as string]];
            const [movido] = desde.splice(initialIndex, 1);
            if (initialGroup === group) {
              desde.splice(index, 0, movido);
              return { ...x, [group as string]: desde };
            }
            const hacia = [...x[group as string]];
            hacia.splice(index, 0, movido);
            return { ...x, [initialGroup as string]: desde, [group as string]: hacia };
          });
        }}
      >
        <div className="grupos-a">
          {Object.entries(grupos).map(([nombre, ids]) => (
            <div key={nombre} className="grupo-a">
              <h4>
                Grupo {nombre} <small>{ids.length}</small>
              </h4>
              <ul>
                {ids.map((id, i) => (
                  <Miembro key={id} id={id} index={i} grupo={nombre} nombre={nombreDe(Number(id))} />
                ))}
              </ul>
            </div>
          ))}
        </div>
      </DragDropProvider>
      {cambiado && (
        <div className="acciones">
          <Boton variante="primario" onClick={guardar}>
            Guardar grupos
          </Boton>
          <Boton onClick={() => setGrupos(inicial())}>Descartar</Boton>
        </div>
      )}
    </div>
  );
}

export default function Formato({ t }: { t: TorneoAdmin }) {
  const accion = useAccionTorneo(t.id);
  const [tipo, setTipo] = useState("eliminacion");
  const generadas = t.etapas.some((e) => e.generada);

  async function mover(i: number, d: -1 | 1) {
    const ids = t.etapas.map((e) => e.id);
    [ids[i], ids[i + d]] = [ids[i + d], ids[i]];
    await accion(() => post(`/torneos/${t.id}/etapas/orden`, { ids }), "Orden actualizado.");
  }

  return (
    <div className="formulario">
      <p className="campo__ayuda">
        El torneo es una secuencia de etapas: los clasificados de una pasan a la siguiente. Configura cada una y genérala cuando estén
        los inscritos: la primera usa las semillas de la pestaña Inscritos.
      </p>
      {t.etapas.map((e, i) => (
        <div key={`${e.id}-${t.actualizado}`} className="etapa-fila">
          {!generadas && t.etapas.length > 1 && (
            <div className="etapa-fila__orden">
              <Boton chico variante="fantasma" disabled={i === 0} onClick={() => mover(i, -1)} aria-label="Subir">
                ↑
              </Boton>
              <Boton chico variante="fantasma" disabled={i === t.etapas.length - 1} onClick={() => mover(i, 1)} aria-label="Bajar">
                ↓
              </Boton>
            </div>
          )}
          <TarjetaEtapa t={t} e={e} indice={i} />
        </div>
      ))}
      <section className="tarjeta-a agregar-etapa">
        <Selector value={tipo} onChange={(e) => setTipo(e.target.value)}>
          {Object.entries(TIPOS).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </Selector>
        <Boton onClick={() => accion(() => post(`/torneos/${t.id}/etapas`, { tipo }), "Etapa agregada.")}>Agregar etapa</Boton>
      </section>
    </div>
  );
}
