import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { del, get, patch, post, type JugadorAdmin, type S } from "../api";
import { SubirImagen } from "../componentes/SubirImagen";
import { Area, Avatar, Boton, Campo, Cargando, Entrada, Insignia, Interruptor, Modal, Selector, Vacio, useAvisos, useConfirmar } from "../ui";

export default function Jugadores() {
  const [archivados, setArchivados] = useState(false);
  const [busqueda, setBusqueda] = useState("");
  const [editando, setEditando] = useState<JugadorAdmin | "nuevo" | null>(null);
  const q = useQuery({ queryKey: ["jugadores", archivados], queryFn: () => get<JugadorAdmin[]>(`/jugadores?archivados=${archivados}`) });
  const lista = (q.data ?? []).filter((j) => !busqueda || `${j.apodo} ${j.nombre_real ?? ""}`.toLowerCase().includes(busqueda.toLowerCase()));

  return (
    <div className="pagina-a">
      <header className="cab">
        <div>
          <h1>Jugadores</h1>
          <p className="cab__sub">Catálogo compartido por todos los torneos: el historial y el salón de la fama salen de aquí.</p>
        </div>
        <Boton variante="primario" onClick={() => setEditando("nuevo")}>
          Nuevo jugador
        </Boton>
      </header>
      <div className="barra-filtros">
        <Entrada placeholder="Buscar" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
        <Interruptor etiqueta="Ver archivados" valor={archivados} onCambio={setArchivados} />
      </div>
      {q.isPending ? (
        <Cargando />
      ) : lista.length === 0 ? (
        <Vacio>No hay jugadores{busqueda ? " que coincidan" : ""}.</Vacio>
      ) : (
        <div className="rejilla-j">
          {lista.map((j) => (
            <button key={j.id} type="button" className={`tarjeta-a jj${j.archivado ? " jj--archivado" : ""}`} onClick={() => setEditando(j)}>
              <Avatar nombre={j.apodo} tono={j.tono_efectivo} url={j.foto?.miniatura} tam={64} />
              <b>{j.apodo}</b>
              <small>
                {j.personaje?.nombre ?? "Sin personaje"} · {j.torneos} torneo{j.torneos === 1 ? "" : "s"}
              </small>
              {j.foto && !j.mostrar_foto && <Insignia tipo="gris">Foto oculta</Insignia>}
            </button>
          ))}
        </div>
      )}
      <Modal abierto={editando !== null} titulo={editando === "nuevo" ? "Nuevo jugador" : "Editar jugador"} onCerrar={() => setEditando(null)}>
        {editando !== null && <FormJugador jugador={editando === "nuevo" ? null : editando} alTerminar={() => setEditando(null)} todos={q.data ?? []} />}
      </Modal>
    </div>
  );
}

function FormJugador({ jugador, alTerminar, todos }: { jugador: JugadorAdmin | null; alTerminar: () => void; todos: JugadorAdmin[] }) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const confirmar = useConfirmar();
  const personajes = useQuery({ queryKey: ["personajes"], queryFn: () => get<S["PersonajeAdmin"][]>("/personajes") });
  const [j, setJ] = useState(jugador);
  const [d, setD] = useState({
    apodo: jugador?.apodo ?? "",
    nombre_real: jugador?.nombre_real ?? "",
    bio: jugador?.bio ?? "",
    contacto: jugador?.contacto ?? "",
    personaje_id: jugador?.personaje?.id ?? null,
    mostrar_foto: jugador?.mostrar_foto ?? true,
    tono: jugador?.tono ?? null,
  });
  const [fusionarCon, setFusionarCon] = useState("");
  const refrescar = () => {
    void qc.invalidateQueries({ queryKey: ["jugadores"] });
    void qc.invalidateQueries({ queryKey: ["torneo"] });
  };

  async function guardar() {
    const cuerpo = { ...d, nombre_real: d.nombre_real || null, bio: d.bio || null, contacto: d.contacto || null };
    try {
      if (j) await patch(`/jugadores/${j.id}`, cuerpo);
      else await post("/jugadores", cuerpo);
      refrescar();
      avisos.ok("Jugador guardado.");
      alTerminar();
    } catch (e) {
      avisos.error(e);
    }
  }

  async function fusionar() {
    const otro = todos.find((x) => x.id === Number(fusionarCon));
    if (!j || !otro) return;
    const si = await confirmar({
      titulo: `Fusionar «${otro.apodo}» en «${j.apodo}»`,
      texto: `Las participaciones de ${otro.apodo} pasan a ${j.apodo} y ${otro.apodo} se borra. Sirve para unificar duplicados.`,
      si: "Fusionar",
      peligro: true,
    });
    if (!si) return;
    try {
      await post(`/jugadores/${j.id}/fusionar`, { otro_id: otro.id });
      refrescar();
      avisos.ok("Jugadores fusionados.");
      alTerminar();
    } catch (e) {
      avisos.error(e);
    }
  }

  async function borrar() {
    if (!j) return;
    if (!(await confirmar({ titulo: `Borrar a ${j.apodo}`, si: "Borrar", peligro: true }))) return;
    try {
      await del(`/jugadores/${j.id}`);
      refrescar();
      avisos.ok("Jugador borrado.");
      alTerminar();
    } catch (e) {
      avisos.error(e);
    }
  }

  async function archivar() {
    if (!j) return;
    try {
      await patch(`/jugadores/${j.id}`, { archivado: !j.archivado });
      refrescar();
      avisos.ok(j.archivado ? "Jugador restaurado." : "Jugador archivado: no aparece al inscribir.");
      alTerminar();
    } catch (e) {
      avisos.error(e);
    }
  }

  const tono = d.tono ?? j?.tono_efectivo ?? 18;
  return (
    <div className="form-j">
      {j && (
        <div className="form-j__foto">
          <Avatar nombre={j.apodo} tono={tono} url={j.foto?.url} tam={120} />
          <div className="acciones">
            <SubirImagen<JugadorAdmin>
              ruta={`/jugadores/${j.id}/foto`}
              aspecto={1}
              redondo
              titulo={`Foto de ${j.apodo}`}
              texto={j.foto ? "Cambiar foto" : "Subir foto"}
              alSubir={(r) => {
                setJ(r);
                refrescar();
              }}
            />
            {j.foto && (
              <Boton
                chico
                variante="fantasma"
                onClick={async () => {
                  setJ(await del<JugadorAdmin>(`/jugadores/${j.id}/foto`));
                  refrescar();
                }}
              >
                Quitar foto
              </Boton>
            )}
          </div>
        </div>
      )}
      <div className="rejilla">
        <Campo etiqueta="Apodo (lo que se muestra)">
          <Entrada value={d.apodo} onChange={(e) => setD({ ...d, apodo: e.target.value })} autoFocus={!j} />
        </Campo>
        <Campo etiqueta="Nombre real" ayuda="Privado: solo se ve en el panel.">
          <Entrada value={d.nombre_real} onChange={(e) => setD({ ...d, nombre_real: e.target.value })} />
        </Campo>
        <Campo etiqueta="Personaje habitual">
          <Selector value={d.personaje_id ?? ""} onChange={(e) => setD({ ...d, personaje_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Ninguno</option>
            {(personajes.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.nombre}
              </option>
            ))}
          </Selector>
        </Campo>
        <Campo etiqueta="Contacto" ayuda="Privado. WhatsApp, Discord…">
          <Entrada value={d.contacto} onChange={(e) => setD({ ...d, contacto: e.target.value })} />
        </Campo>
        <Campo etiqueta="Bio pública" ancho>
          <Area value={d.bio} maxLength={600} onChange={(e) => setD({ ...d, bio: e.target.value })} />
        </Campo>
        <Campo etiqueta="Color del aura" ayuda="Fondo de su carta y de sus iniciales.">
          <div className="tono">
            <input type="range" min={0} max={359} value={tono} onChange={(e) => setD({ ...d, tono: Number(e.target.value) })} />
            <span className="tono__muestra" style={{ background: `hsl(${tono} 80% 50%)` }} />
          </div>
        </Campo>
        <div className="campo">
          <Interruptor etiqueta="Mostrar la foto en el sitio" valor={d.mostrar_foto} onCambio={(v) => setD({ ...d, mostrar_foto: v })} />
        </div>
      </div>
      <div className="acciones acciones--fin">
        {j && (
          <>
            <Boton variante="fantasma" onClick={archivar}>
              {j.archivado ? "Restaurar" : "Archivar"}
            </Boton>
            {j.torneos === 0 && (
              <Boton variante="fantasma" className="peligro-txt" onClick={borrar}>
                Borrar
              </Boton>
            )}
          </>
        )}
        <Boton variante="primario" onClick={guardar} disabled={!d.apodo.trim()}>
          Guardar
        </Boton>
      </div>
      {j && (
        <details className="fusion">
          <summary>Fusionar un duplicado en este jugador</summary>
          <div className="fila-form">
            <Selector value={fusionarCon} onChange={(e) => setFusionarCon(e.target.value)}>
              <option value="">Elegir jugador…</option>
              {todos.filter((x) => x.id !== j.id).map((x) => (
                <option key={x.id} value={x.id}>
                  {x.apodo}
                </option>
              ))}
            </Selector>
            <Boton disabled={!fusionarCon} onClick={fusionar}>
              Fusionar
            </Boton>
          </div>
        </details>
      )}
    </div>
  );
}
