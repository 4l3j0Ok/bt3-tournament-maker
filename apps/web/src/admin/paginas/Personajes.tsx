import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { del, get, patch, post, type PersonajeAdmin } from "../api";
import { SubirImagen } from "../componentes/SubirImagen";
import { Boton, Campo, Cargando, Entrada, Insignia, Interruptor, Modal, useAvisos, useConfirmar } from "../ui";

export default function Personajes() {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const confirmar = useConfirmar();
  const q = useQuery({ queryKey: ["personajes"], queryFn: () => get<PersonajeAdmin[]>("/personajes") });
  const [nuevo, setNuevo] = useState(false);
  const [nombre, setNombre] = useState("");
  const [editando, setEditando] = useState<PersonajeAdmin | null>(null);
  const [alias, setAlias] = useState("");
  const refrescar = () => void qc.invalidateQueries({ queryKey: ["personajes"] });

  async function crear() {
    try {
      await post("/personajes", { nombre, alias: [] });
      refrescar();
      setNuevo(false);
      setNombre("");
      avisos.ok("Personaje creado. Súbele una imagen.");
    } catch (e) {
      avisos.error(e);
    }
  }

  async function guardarAlias(p: PersonajeAdmin) {
    try {
      await patch(`/personajes/${p.id}`, { alias: alias.split(",").map((x) => x.trim()).filter(Boolean) });
      refrescar();
      setEditando(null);
      avisos.ok("Alias guardados.");
    } catch (e) {
      avisos.error(e);
    }
  }

  return (
    <div className="pagina-a">
      <header className="cab">
        <div>
          <h1>Personajes</h1>
          <p className="cab__sub">Arte que se muestra en las cartas. Ideal: PNG con fondo transparente, figura entera, vertical.</p>
        </div>
        <Boton variante="primario" onClick={() => setNuevo(true)}>
          Nuevo personaje
        </Boton>
      </header>
      {q.isPending ? (
        <Cargando />
      ) : (
        <div className="rejilla-p">
          {(q.data ?? []).map((p) => (
            <article key={p.id} className={`tarjeta-a pj${p.activo ? "" : " pj--inactivo"}`}>
              <div className="pj__img">{p.imagen ? <img src={p.imagen.miniatura} alt="" loading="lazy" /> : <span>Sin imagen</span>}</div>
              <b>{p.nombre}</b>
              <small>
                {p.usos} uso{p.usos === 1 ? "" : "s"}
                {p.alias.length > 0 && ` · ${p.alias.join(", ")}`}
              </small>
              {!p.activo && <Insignia tipo="gris">Inactivo</Insignia>}
              <div className="acciones">
                <SubirImagen<PersonajeAdmin> ruta={`/personajes/${p.id}/imagen`} aspecto={2 / 3} titulo={`Arte de ${p.nombre}`} texto="Imagen" alSubir={refrescar} />
                <Boton
                  chico
                  variante="fantasma"
                  onClick={() => {
                    setEditando(p);
                    setAlias(p.alias.join(", "));
                  }}
                >
                  Editar
                </Boton>
              </div>
            </article>
          ))}
        </div>
      )}
      <Modal abierto={nuevo} titulo="Nuevo personaje" onCerrar={() => setNuevo(false)} chico>
        <Campo etiqueta="Nombre">
          <Entrada value={nombre} onChange={(e) => setNombre(e.target.value)} autoFocus />
        </Campo>
        <div className="acciones acciones--fin">
          <Boton variante="primario" disabled={!nombre.trim()} onClick={crear}>
            Crear
          </Boton>
        </div>
      </Modal>
      <Modal abierto={editando !== null} titulo={editando?.nombre ?? ""} onCerrar={() => setEditando(null)} chico>
        {editando && (
          <>
            <Campo etiqueta="Alias" ayuda="Separados por coma. Sirven al pegar listas: «Frieza» encuentra a Freezer.">
              <Entrada value={alias} onChange={(e) => setAlias(e.target.value)} />
            </Campo>
            <Interruptor
              etiqueta="Activo (aparece al elegir personaje)"
              valor={editando.activo}
              onCambio={async (v) => {
                await patch(`/personajes/${editando.id}`, { activo: v });
                setEditando({ ...editando, activo: v });
                refrescar();
              }}
            />
            <div className="acciones acciones--fin">
              {editando.usos === 0 && (
                <Boton
                  variante="fantasma"
                  className="peligro-txt"
                  onClick={async () => {
                    if (!(await confirmar({ titulo: `Borrar ${editando.nombre}`, si: "Borrar", peligro: true }))) return;
                    try {
                      await del(`/personajes/${editando.id}`);
                      refrescar();
                      setEditando(null);
                    } catch (e) {
                      avisos.error(e);
                    }
                  }}
                >
                  Borrar
                </Boton>
              )}
              <Boton variante="primario" onClick={() => guardarAlias(editando)}>
                Guardar
              </Boton>
            </div>
          </>
        )}
      </Modal>
    </div>
  );
}
