import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { del, get, patch, post, type S, type TorneoAdmin } from "../../api";
import { Area, Boton, Campo, Cargando, Entrada, Insignia, Modal, Pestanas, Selector, Vacio, copiar, useAvisos, useConfirmar } from "../../ui";

type Inv = S["InvitacionAdmin"];
type Filtro = "todas" | "pendiente" | "aceptada" | "rechazada";

const VALIDEZ: [string, string][] = [
  ["", "No vence"],
  ["7", "7 días"],
  ["30", "30 días"],
  ["90", "90 días"],
];

const ESTADO: Record<string, [string, string]> = {
  pendiente: ["Pendiente", "azul"],
  aceptada: ["Confirmó", "verde"],
  rechazada: ["Rechazó", "rojo"],
  vencida: ["Vencida", "gris"],
  revocada: ["Revocada", "gris"],
};

const plural = (n: number, uno: string, varios = `${uno}s`) => `${n} ${n === 1 ? uno : varios}`;

const fecha = (iso?: string | null) => (iso ? new Date(iso).toLocaleString("es-AR", { dateStyle: "medium", timeStyle: "short" }) : "—");

export default function Invitaciones({ t }: { t: TorneoAdmin }) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const confirmar = useConfirmar();
  const q = useQuery({ queryKey: ["invitaciones", t.id], queryFn: () => get<S["ListaInvitaciones"]>(`/torneos/${t.id}/invitaciones`) });
  const catalogo = useQuery({ queryKey: ["jugadores", false], queryFn: () => get<S["JugadorAdmin"][]>("/jugadores?archivados=false") });
  const [modo, setModo] = useState<"una" | "varias">("una");
  const [para, setPara] = useState("");
  const [lista, setLista] = useState("");
  const [organizador, setOrganizador] = useState<string | null>(null);
  const [validez, setValidez] = useState("");
  const [creando, setCreando] = useState(false);
  const [filtro, setFiltro] = useState<Filtro>("todas");
  const [editando, setEditando] = useState<Inv | null>(null);
  const [nombreOrganiza, setNombreOrganiza] = useState("");
  const [nombrePara, setNombrePara] = useState("");
  const [ocupada, setOcupada] = useState<number | null>(null);

  if (q.isPending) return <Cargando />;
  if (q.isError) return <p className="error-a">{q.error.message}</p>;
  const { invitaciones, base_publica } = q.data;
  const quien = organizador ?? q.data.organizador_sugerido;
  const enlace = (i: Inv) => i.url ?? `${location.origin}/i/${i.token}`;
  const refrescar = async () => {
    await Promise.all([
      qc.invalidateQueries({ queryKey: ["invitaciones", t.id] }),
      qc.invalidateQueries({ queryKey: ["torneo", t.id] }),
      qc.invalidateQueries({ queryKey: ["jugadores"] }),
    ]);
  };

  const cuenta = (e: string) => invitaciones.filter((i) => i.estado === e).length;
  const pendientes = cuenta("pendiente");
  const libres = Math.max(0, t.cupos - t.inscripciones.length);
  const visibles = invitaciones.filter((i) => filtro === "todas" || i.estado === filtro);

  const apodoExacto = catalogo.data?.find((j) => j.apodo.toLowerCase() === para.trim().toLowerCase());
  const yaInscrito = apodoExacto && t.inscripciones.some((i) => i.jugador.id === apodoExacto.id);
  const sugerencias = (catalogo.data ?? []).filter((j) => !t.inscripciones.some((i) => i.jugador.id === j.id));

  async function ejecutar<R>(id: number | null, hacer: () => Promise<R>, mensaje?: string): Promise<R | undefined> {
    setOcupada(id);
    try {
      const r = await hacer();
      await refrescar();
      if (mensaje) avisos.ok(mensaje);
      return r;
    } catch (e) {
      avisos.error(e);
      return undefined;
    } finally {
      setOcupada(null);
    }
  }

  async function crear() {
    setCreando(true);
    const comun = { organizador: quien, dias_validez: validez ? Number(validez) : null };
    if (modo === "una") {
      const r = await ejecutar(null, () => post<Inv>(`/torneos/${t.id}/invitaciones`, { destinatario: para, jugador_id: apodoExacto?.id ?? null, ...comun }));
      if (r) {
        setPara("");
        setOrganizador(null);
        await copiar(enlace(r));
        avisos.ok(`Invitación para ${r.destinatario} generada. El enlace ya está copiado.`);
      }
    } else {
      const r = await ejecutar(null, () => post<S["LoteInvitaciones"]>(`/torneos/${t.id}/invitaciones/lote`, { destinatarios: lista.split("\n"), ...comun }));
      if (r) {
        setLista("");
        avisos.ok(`${r.creadas.length} invitaciones generadas.`);
        if (r.omitidas.length) avisos.error(`No se crearon: ${r.omitidas.join(" · ")}`);
      }
    }
    setCreando(false);
  }

  async function copiarEnlace(i: Inv) {
    await copiar(enlace(i));
    avisos.ok(`Enlace de ${i.destinatario} copiado.`);
  }

  async function borrar(i: Inv) {
    const respondida = i.estado === "aceptada" || i.estado === "rechazada";
    const si = await confirmar({
      titulo: `Borrar la invitación de ${i.destinatario}`,
      texto: respondida
        ? "Se borra el registro de su respuesta. Su inscripción en el torneo no cambia."
        : "El enlace dejará de funcionar y su imagen se borra.",
      si: "Borrar",
      peligro: true,
    });
    if (si) await ejecutar(i.id, () => del(`/invitaciones/${i.id}`), "Invitación borrada.");
  }

  const mensaje = (i: Inv) => `Hola ${i.destinatario}, te invito a ${t.titulo}. Confirma si vienes aquí: ${enlace(i)}`;
  const quitar = (i: Inv) => i.quitado;

  return (
    <div className="columnas columnas--inscritos">
      <section className="tarjeta-a">
        <header className="tarjeta-a__cab">
          <h2 className="tarjeta-a__titulo">Invitaciones</h2>
          <p className="cab__sub">
            {plural(pendientes, "pendiente")} · {plural(cuenta("aceptada"), "confirmada")} · {plural(cuenta("rechazada"), "rechazada")} · {plural(libres, "lugar libre", "lugares libres")}
          </p>
        </header>
        {pendientes > libres && (
          <p className="alerta alerta--info">
            Hay más invitaciones pendientes ({pendientes}) que lugares libres ({libres}). Los lugares se dan por orden de confirmación.
          </p>
        )}
        {invitaciones.length > 0 && (
          <Pestanas<Filtro>
            valor={filtro}
            onCambio={setFiltro}
            opciones={[
              ["todas", "Todas", invitaciones.length],
              ["pendiente", "Pendientes", pendientes],
              ["aceptada", "Confirmadas", cuenta("aceptada")],
              ["rechazada", "Rechazadas", cuenta("rechazada")],
            ]}
          />
        )}
        {invitaciones.length === 0 ? (
          <Vacio>
            Todavía no invitaste a nadie. Cada invitación es personal: un enlace por persona, que se puede responder una sola vez. Quien la reciba confirma o rechaza
            desde ahí, y si confirma queda inscrito.
          </Vacio>
        ) : visibles.length === 0 ? (
          <Vacio>No hay invitaciones con este filtro.</Vacio>
        ) : (
          <ul className="invitaciones">
            {visibles.map((i) => {
              const [texto, tipo] = ESTADO[i.estado];
              const pendiente = i.estado === "pendiente";
              return (
                <li key={i.id} className={pendiente || i.estado === "aceptada" ? "" : "invitacion--inactiva"}>
                  {i.imagen ? (
                    <img className="invitacion__img" src={i.imagen} alt={`Invitación para ${i.destinatario}`} loading="lazy" />
                  ) : (
                    <div className="invitacion__img invitacion__img--vacia">Sin imagen</div>
                  )}
                  <div className="invitacion__info">
                    <p>
                      <Insignia tipo={tipo}>{texto}</Insignia> <b className="invitacion__para">{i.destinatario}</b>
                      {i.jugador_id && <small className="invitacion__cat"> · del catálogo</small>}
                    </p>
                    {i.estado === "aceptada" && (
                      <p className="invitacion__nota invitacion__nota--ok">
                        {quitar(i) ? (
                          <>Confirmó el {fecha(i.respondida)}, pero ya no está inscrito.</>
                        ) : (
                          <>
                            Confirmó el {fecha(i.respondida)} como <b>{i.apodo}</b>
                            {i.personaje && <> con {i.personaje}</>}
                          </>
                        )}
                      </p>
                    )}
                    {i.estado === "rechazada" && (
                      <p className="invitacion__nota invitacion__nota--no">
                        Rechazó el {fecha(i.respondida)}
                        {i.motivo && <> · Dijo: «{i.motivo}»</>}
                      </p>
                    )}
                    {pendiente && <code className="invitacion__url">{enlace(i)}</code>}
                    <small>
                      Organiza {i.organizador} · {i.visitas} visita{i.visitas === 1 ? "" : "s"}
                      {pendiente && i.ultima_visita && ` · la abrió ${fecha(i.ultima_visita)}`} · creada {fecha(i.creada)}
                      {pendiente && i.expira && ` · vence ${fecha(i.expira)}`}
                    </small>
                    <div className="acciones">
                      {pendiente && (
                        <>
                          <Boton chico variante="primario" onClick={() => copiarEnlace(i)}>
                            Copiar enlace
                          </Boton>
                          <a className="b b--normal b--chico" href={`https://wa.me/?text=${encodeURIComponent(mensaje(i))}`} target="_blank" rel="noopener">
                            WhatsApp
                          </a>
                          <a className="b b--normal b--chico" href={`/i/${i.token}`} target="_blank" rel="noopener">
                            Ver página
                          </a>
                        </>
                      )}
                      {(i.estado === "rechazada" || quitar(i)) && (
                        <Boton chico variante="primario" cargando={ocupada === i.id} onClick={() => ejecutar(i.id, () => post(`/invitaciones/${i.id}/reabrir`), "Invitación reabierta: puede responder de nuevo.")}>
                          Reabrir
                        </Boton>
                      )}
                      {i.imagen && (
                        <Boton chico cargando={ocupada === i.id} onClick={() => ejecutar(i.id, () => post(`/invitaciones/${i.id}/regenerar`), "Imagen regenerada con los datos actuales.")}>
                          Regenerar imagen
                        </Boton>
                      )}
                      <Boton
                        chico
                        variante="fantasma"
                        onClick={() => {
                          setEditando(i);
                          setNombreOrganiza(i.organizador);
                          setNombrePara(i.destinatario);
                        }}
                      >
                        Editar
                      </Boton>
                      {pendiente && (
                        <Boton chico variante="fantasma" onClick={() => ejecutar(i.id, () => patch(`/invitaciones/${i.id}`, { activa: false }), "Invitación revocada: el enlace ya no funciona.")}>
                          Revocar
                        </Boton>
                      )}
                      {i.estado === "revocada" && (
                        <Boton chico variante="fantasma" onClick={() => ejecutar(i.id, () => patch(`/invitaciones/${i.id}`, { activa: true, expira: null }), "Invitación reactivada, sin vencimiento.")}>
                          Reactivar
                        </Boton>
                      )}
                      <Boton chico variante="fantasma" className="peligro-txt" onClick={() => borrar(i)}>
                        Borrar
                      </Boton>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Nueva invitación</h2>
        <Pestanas<"una" | "varias"> valor={modo} onCambio={setModo} opciones={[["una", "Una persona"], ["varias", "Varias a la vez"]]} />

        {modo === "una" ? (
          <Campo
            etiqueta="¿Para quién es?"
            ayuda={
              yaInscrito ? (
                <span className="error-a">{apodoExacto?.apodo} ya está inscrito en este torneo.</span>
              ) : apodoExacto ? (
                <>Es <b>{apodoExacto.apodo}</b>, del catálogo: se inscribirá con su perfil e historial.</>
              ) : para.trim() ? (
                "Persona nueva: al confirmar elegirá su apodo y se creará su perfil."
              ) : (
                "Escribe un nombre o elige a alguien del catálogo."
              )
            }
          >
            <Entrada value={para} maxLength={60} list="catalogo-invitar" onChange={(e) => setPara(e.target.value)} placeholder="Nombre de quien invitas" autoFocus />
            <datalist id="catalogo-invitar">
              {sugerencias.map((j) => (
                <option key={j.id} value={j.apodo} />
              ))}
            </datalist>
          </Campo>
        ) : (
          <Campo etiqueta="Un nombre por línea" ayuda="Se genera un enlace distinto para cada uno. Quien ya esté en el catálogo queda vinculado a su perfil." ancho>
            <Area value={lista} onChange={(e) => setLista(e.target.value)} rows={7} placeholder={"Ana\nBeto\nCarla"} />
          </Campo>
        )}

        <Campo etiqueta="Organizado por" ayuda="Sale en el pie de la imagen y en la página.">
          <Entrada value={quien} maxLength={60} onChange={(e) => setOrganizador(e.target.value)} placeholder="Alejo" />
        </Campo>
        <Campo etiqueta="Validez">
          <Selector value={validez} onChange={(e) => setValidez(e.target.value)}>
            {VALIDEZ.map(([v, texto]) => (
              <option key={v} value={v}>
                {texto}
              </option>
            ))}
          </Selector>
        </Campo>
        <Boton variante="primario" cargando={creando} disabled={!quien.trim() || (modo === "una" ? !para.trim() || Boolean(yaInscrito) : !lista.trim())} onClick={crear}>
          {modo === "una" ? "Generar invitación" : "Generar invitaciones"}
        </Boton>
        <p className="campo__ayuda">
          La persona abre su enlace, confirma o rechaza, y listo: si confirma, queda inscrita en el torneo con el personaje que elija. El enlace sirve una sola vez. La imagen se genera ahora; si cambias el torneo después,
          usa «Regenerar imagen». Aunque el torneo sea un borrador, quien recibe la invitación no ve a los demás inscritos ni el cuadro.
        </p>
        {!base_publica && (
          <p className="alerta alerta--info">
            Falta definir <code>BT3_URL_PUBLICA</code> en la API: sin eso, el enlace usa esta dirección ({location.origin}), que no es la pública.
          </p>
        )}
      </section>

      <Modal abierto={editando !== null} titulo={`Editar invitación de ${editando?.destinatario ?? ""}`} onCerrar={() => setEditando(null)} chico>
        {editando && (
          <>
            <Campo
              etiqueta="Para quién"
              ayuda={editando.jugador_id ? "Vinculada a un jugador del catálogo: su nombre sale de ahí." : editando.estado !== "pendiente" ? "Ya respondió: no se puede cambiar." : "Se vuelve a generar la imagen."}
            >
              <Entrada value={nombrePara} maxLength={60} disabled={Boolean(editando.jugador_id) || editando.estado !== "pendiente"} onChange={(e) => setNombrePara(e.target.value)} />
            </Campo>
            <Campo etiqueta="Organizado por" ayuda="El enlace es el mismo; la imagen se rehace.">
              <Entrada value={nombreOrganiza} maxLength={60} onChange={(e) => setNombreOrganiza(e.target.value)} />
            </Campo>
            <div className="acciones acciones--fin">
              <Boton onClick={() => setEditando(null)}>Cancelar</Boton>
              <Boton
                variante="primario"
                disabled={!nombreOrganiza.trim() || !nombrePara.trim()}
                onClick={async () => {
                  const cambios: Record<string, string> = { organizador: nombreOrganiza };
                  if (editando.estado === "pendiente" && !editando.jugador_id) cambios.destinatario = nombrePara;
                  if (await ejecutar(editando.id, () => patch(`/invitaciones/${editando.id}`, cambios), "Invitación actualizada.")) setEditando(null);
                }}
              >
                Guardar
              </Boton>
            </div>
          </>
        )}
      </Modal>
    </div>
  );
}
