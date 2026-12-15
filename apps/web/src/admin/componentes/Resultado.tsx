import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { aLocal, deLocal, del, fechaCorta, get, patch, post, put, type Partido, type S } from "../api";
import { Avatar, Boton, Campo, Entrada, Insignia, Interruptor, Modal, useAvisos } from "../ui";

type Participante = S["Participante"];

export const ESTADO_PARTIDO: Record<string, [string, string]> = {
  pendiente: ["Esperando", "gris"],
  listo: ["Por jugar", "azul"],
  jugado: ["Jugado", "verde"],
  wo: ["W.O.", "verde"],
  bye: ["Pase directo", "gris"],
  no_necesario: ["No hizo falta", "gris"],
  invalido: ["Revisar", "rojo"],
};

export function nombreLado(p: Partido, lado: "a" | "b", jug: Map<number, Participante>): string {
  const l = p[lado];
  return jug.get(l.jugador ?? -1)?.nombre ?? (l.bye ? "Pase directo" : (l.origen ?? "Por definir"));
}

export function FilaPartido({
  partido,
  jug,
  zona,
  torneoId,
}: {
  partido: Partido;
  jug: Map<number, Participante>;
  zona: string;
  torneoId: number;
}) {
  const [abierto, setAbierto] = useState(false);
  const [estado, clase] = ESTADO_PARTIDO[partido.estado] ?? [partido.estado, "gris"];
  const editable = ["listo", "jugado", "wo", "invalido"].includes(partido.estado);
  const a = jug.get(partido.a.jugador ?? -1);
  const b = jug.get(partido.b.jugador ?? -1);
  const marcador =
    partido.estado === "wo" ? "W.O." : partido.a.puntaje != null ? `${partido.a.puntaje} – ${partido.b.puntaje}` : "vs";
  return (
    <>
      <button
        type="button"
        className={`fp fp--${partido.estado}${partido.en_vivo ? " fp--vivo" : ""}`}
        onClick={() => setAbierto(true)}
        disabled={partido.estado === "bye" || partido.estado === "no_necesario"}
      >
        <span className="fp__titulo">
          {partido.titulo}
          <small>{partido.en_vivo ? "● En vivo" : fechaCorta(partido.fecha, zona)}</small>
        </span>
        <span className={`fp__j${partido.a.gano ? " gana" : ""}`}>
          {a && <Avatar nombre={a.nombre} tono={a.tono} url={a.foto?.miniatura} tam={26} />}
          {nombreLado(partido, "a", jug)}
        </span>
        <b className="fp__m">{marcador}</b>
        <span className={`fp__j fp__j--der${partido.b.gano ? " gana" : ""}`}>
          {nombreLado(partido, "b", jug)}
          {b && <Avatar nombre={b.nombre} tono={b.tono} url={b.foto?.miniatura} tam={26} />}
        </span>
        <span className="fp__estado">
          <Insignia tipo={clase}>{estado}</Insignia>
          {editable && <span className="fp__ed">Editar</span>}
        </span>
      </button>
      <Modal abierto={abierto} titulo={`${partido.etapa} · ${partido.titulo}`} onCerrar={() => setAbierto(false)}>
        <EditorResultado partido={partido} jug={jug} zona={zona} torneoId={torneoId} alTerminar={() => setAbierto(false)} />
      </Modal>
    </>
  );
}

export function EditorResultado({
  partido,
  jug,
  zona,
  torneoId,
  alTerminar,
}: {
  partido: Partido;
  jug: Map<number, Participante>;
  zona: string;
  torneoId: number;
  alTerminar: () => void;
}) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const [ocupado, setOcupado] = useState(false);
  const [fecha, setFecha] = useState(aLocal(partido.fecha, zona));
  const [notas, setNotas] = useState(partido.notas ?? "");
  const necesarios = (partido.mejor_de + 1) / 2;
  const a = nombreLado(partido, "a", jug);
  const b = nombreLado(partido, "b", jug);
  const cargable = ["listo", "jugado", "wo", "invalido"].includes(partido.estado);

  const refrescar = () => {
    void qc.invalidateQueries({ queryKey: ["torneo", torneoId] });
    void qc.invalidateQueries({ queryKey: ["panel"] });
  };

  async function deshacerUltimo() {
    try {
      const [ultimo] = await get<S["AuditoriaFila"][]>(`/torneos/${torneoId}/auditoria?limite=1`);
      if (ultimo?.deshacible) {
        await post(`/auditoria/${ultimo.id}/deshacer`);
        avisos.info("Resultado deshecho.");
        refrescar();
      }
    } catch (e) {
      avisos.error(e);
    }
  }

  async function cargar(cuerpo: S["Resultado"]) {
    setOcupado(true);
    try {
      const r = await put<S["ResultadoCarga"]>(`/partidos/${partido.id}/resultado`, cuerpo);
      avisos.ok("Resultado guardado.", { texto: "Deshacer", hacer: deshacerUltimo });
      if (r.invalidados.length) {
        avisos.error(`Ojo: ${r.invalidados.length} resultado(s) posteriores quedaron de otro cruce y hay que revisarlos.`);
      }
      if (r.campeon != null) avisos.ok(`🏆 ¡Tenemos campeón: ${jug.get(r.campeon)?.nombre ?? ""}!`);
      refrescar();
      alTerminar();
    } catch (e) {
      avisos.error(e);
    } finally {
      setOcupado(false);
    }
  }

  async function borrar() {
    setOcupado(true);
    try {
      await del(`/partidos/${partido.id}/resultado`);
      avisos.ok("Resultado borrado.", { texto: "Deshacer", hacer: deshacerUltimo });
      refrescar();
      alTerminar();
    } catch (e) {
      avisos.error(e);
    } finally {
      setOcupado(false);
    }
  }

  async function guardarDatos(cambios: S["PartidoCambio"], mensaje: string) {
    setOcupado(true);
    try {
      await patch(`/partidos/${partido.id}`, cambios);
      avisos.ok(mensaje);
      refrescar();
    } catch (e) {
      avisos.error(e);
    } finally {
      setOcupado(false);
    }
  }

  const opcionesA = Array.from({ length: necesarios }, (_, k) => [necesarios, k] as const);
  const opcionesB = Array.from({ length: necesarios }, (_, k) => [necesarios - 1 - k, necesarios] as const);

  return (
    <div className="editor">
      {partido.aviso && <p className="alerta">{partido.aviso}</p>}
      {cargable ? (
        <>
          <p className="editor__ayuda">Al mejor de {partido.mejor_de}. Toca el marcador final:</p>
          <div className="editor__lados">
            <div>
              <h3>Gana {a}</h3>
              <div className="marcadores">
                {opcionesA.map(([x, y]) => (
                  <button
                    key={`a${y}`}
                    type="button"
                    className={`marcador${partido.a.puntaje === x && partido.b.puntaje === y ? " marcador--actual" : ""}`}
                    disabled={ocupado}
                    onClick={() => cargar({ puntos_a: x, puntos_b: y, wo: null })}
                  >
                    {x}–{y}
                  </button>
                ))}
              </div>
              <Boton chico variante="fantasma" disabled={ocupado} onClick={() => cargar({ wo: "a", puntos_a: null, puntos_b: null })}>
                W.O. a favor de {a}
              </Boton>
            </div>
            <div>
              <h3>Gana {b}</h3>
              <div className="marcadores">
                {opcionesB.map(([x, y]) => (
                  <button
                    key={`b${x}`}
                    type="button"
                    className={`marcador${partido.a.puntaje === x && partido.b.puntaje === y ? " marcador--actual" : ""}`}
                    disabled={ocupado}
                    onClick={() => cargar({ puntos_a: x, puntos_b: y, wo: null })}
                  >
                    {x}–{y}
                  </button>
                ))}
              </div>
              <Boton chico variante="fantasma" disabled={ocupado} onClick={() => cargar({ wo: "b", puntos_a: null, puntos_b: null })}>
                W.O. a favor de {b}
              </Boton>
            </div>
          </div>
          {(partido.estado === "jugado" || partido.estado === "wo" || partido.estado === "invalido") && (
            <Boton variante="peligro" chico disabled={ocupado} onClick={borrar}>
              Borrar resultado
            </Boton>
          )}
        </>
      ) : (
        <p className="editor__ayuda">Todavía no se sabe quiénes juegan: puedes programarlo igual.</p>
      )}

      <hr />
      <div className="rejilla">
        <Campo etiqueta={`Fecha y hora (${zona.split("/").pop()?.replaceAll("_", " ")})`}>
          <Entrada type="datetime-local" value={fecha} onChange={(e) => setFecha(e.target.value)} />
        </Campo>
        <Campo etiqueta="Nota pública" ayuda="Por ejemplo: «Se juega en lo de Juan».">
          <Entrada value={notas} maxLength={255} onChange={(e) => setNotas(e.target.value)} />
        </Campo>
      </div>
      <div className="acciones">
        <Boton
          disabled={ocupado}
          onClick={() => guardarDatos({ fecha: deLocal(fecha, zona), notas: notas || null }, "Datos del partido guardados.")}
        >
          Guardar fecha y nota
        </Boton>
        {partido.estado === "listo" && (
          <Interruptor
            etiqueta="En vivo ahora"
            valor={partido.en_vivo}
            onCambio={(v) => guardarDatos({ en_vivo: v }, v ? "Marcado en vivo." : "Ya no está en vivo.")}
          />
        )}
      </div>
    </div>
  );
}
