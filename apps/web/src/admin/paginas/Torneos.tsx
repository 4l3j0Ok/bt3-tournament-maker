import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { ESTADOS, TIPOS, api, deLocal, get, post, type S } from "../api";
import { Avatar, Boton, Campo, Cargando, Entrada, Insignia, Modal, Vacio, useAvisos } from "../ui";
import { SelectorZona, zonaActual } from "../componentes/SelectorZona";

const CLASE_ESTADO: Record<string, string> = { borrador: "gris", inscripciones: "azul", en_curso: "verde", finalizado: "oro" };

export default function Torneos() {
  const [params, setParams] = useSearchParams();
  const q = useQuery({ queryKey: ["torneos"], queryFn: () => get<S["TorneoFila"][]>("/torneos") });
  const nuevo = params.get("nuevo") === "1";
  const qc = useQueryClient();
  const navegar = useNavigate();
  const avisos = useAvisos();

  async function importar(f: File | undefined) {
    if (!f) return;
    const datos = new FormData();
    datos.append("archivo", f);
    try {
      const t = await api<S["TorneoAdmin"]>("POST", "/torneos/importar", datos);
      void qc.invalidateQueries({ queryKey: ["torneos"] });
      avisos.ok(`Importado «${t.titulo}» como borrador.`);
      navegar(`/torneos/${t.id}`);
    } catch (e) {
      avisos.error(e);
    }
  }

  return (
    <div className="pagina-a">
      <header className="cab">
        <h1>Torneos</h1>
        <div className="acciones">
          <label className="b b--normal subir">
            Importar JSON
            <input type="file" accept="application/json,.json" onChange={(e) => importar(e.target.files?.[0])} />
          </label>
          <Boton variante="primario" onClick={() => setParams({ nuevo: "1" })}>
            Nuevo torneo
          </Boton>
        </div>
      </header>
      {q.isPending ? (
        <Cargando />
      ) : q.isError ? (
        <p className="error-a">{q.error.message}</p>
      ) : q.data.length === 0 ? (
        <Vacio>
          <p>Todavía no hay torneos.</p>
          <Boton variante="primario" onClick={() => setParams({ nuevo: "1" })}>
            Crear el primero
          </Boton>
        </Vacio>
      ) : (
        <div className="rejilla-t">
          {q.data.map((t) => (
            <Link key={t.id} to={`/torneos/${t.id}`} className="tarjeta-a tt-a">
              <div className="tt-a__cab">
                <Insignia tipo={CLASE_ESTADO[t.estado]}>{ESTADOS[t.estado]}</Insignia>
                {t.es_actual && <Insignia tipo="ki">Actual</Insignia>}
              </div>
              <h2>{t.titulo}</h2>
              <p className="cab__sub">
                {t.formato} · {t.inscritos}/{t.cupos} inscritos
              </p>
              <div className="barra-avance">
                <span style={{ width: `${t.total ? (t.jugados / t.total) * 100 : 0}%` }} />
              </div>
              <p className="cab__sub">
                {t.jugados}/{t.total} combates
              </p>
              {t.campeon && (
                <p className="tt-a__campeon">
                  <Avatar nombre={t.campeon.nombre} tono={t.campeon.tono} url={t.campeon.foto?.miniatura} tam={24} /> 🏆{" "}
                  {t.campeon.nombre}
                </p>
              )}
            </Link>
          ))}
        </div>
      )}
      <Modal abierto={nuevo} titulo="Nuevo torneo" onCerrar={() => setParams({})} grande>
        <Asistente alCrear={(id) => navegar(`/torneos/${id}`)} />
      </Modal>
    </div>
  );
}

function Asistente({ alCrear }: { alCrear: (id: number) => void }) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const plantillas = useQuery({ queryKey: ["plantillas"], queryFn: () => get<S["Plantilla"][]>("/plantillas") });
  const jugadores = useQuery({ queryKey: ["jugadores"], queryFn: () => get<S["JugadorAdmin"][]>("/jugadores") });
  const [paso, setPaso] = useState(0);
  const [titulo, setTitulo] = useState("");
  const [subtitulo, setSubtitulo] = useState("");
  const [fecha, setFecha] = useState("");
  const [lugar, setLugar] = useState("");
  const [cupos, setCupos] = useState(16);
  const [zona, setZona] = useState(zonaActual(Intl.DateTimeFormat().resolvedOptions().timeZone || "America/Argentina/Buenos_Aires"));
  const [plantilla, setPlantilla] = useState("grupos_llaves");
  const [elegidos, setElegidos] = useState<number[]>([]);
  const [filtro, setFiltro] = useState("");
  const [creando, setCreando] = useState(false);

  async function crear() {
    setCreando(true);
    try {
      const t = await post<S["TorneoAdmin"]>("/torneos", {
        titulo,
        subtitulo: subtitulo || null,
        fecha_inicio: deLocal(fecha, zona),
        zona_horaria: zona,
        lugar: lugar || null,
        cupos,
        plantilla,
        jugadores: elegidos,
      });
      void qc.invalidateQueries({ queryKey: ["torneos"] });
      avisos.ok("Torneo creado como borrador. Ajusta el formato y genera la primera etapa.");
      alCrear(t.id);
    } catch (e) {
      avisos.error(e);
    } finally {
      setCreando(false);
    }
  }

  const pasos = ["Datos", "Formato", "Jugadores"];
  const visibles = (jugadores.data ?? []).filter((j) => j.apodo.toLowerCase().includes(filtro.toLowerCase()));

  return (
    <div className="asistente">
      <ol className="pasos-a">
        {pasos.map((p, i) => (
          <li key={p} className={i === paso ? "actual" : i < paso ? "hecho" : ""}>
            <span>{i + 1}</span> {p}
          </li>
        ))}
      </ol>

      {paso === 0 && (
        <div className="rejilla">
          <Campo etiqueta="Título" ancho>
            <Entrada value={titulo} onChange={(e) => setTitulo(e.target.value)} placeholder="Copa Kaio 2027" autoFocus />
          </Campo>
          <Campo etiqueta="Subtítulo" ancho>
            <Entrada value={subtitulo} onChange={(e) => setSubtitulo(e.target.value)} placeholder="Entre amigos. Un solo campeón." />
          </Campo>
          <Campo etiqueta="Fecha de inicio" ayuda="La cuenta regresiva apunta aquí.">
            <Entrada type="datetime-local" value={fecha} onChange={(e) => setFecha(e.target.value)} />
          </Campo>
          <Campo etiqueta="Zona horaria">
            <SelectorZona valor={zona} onCambio={setZona} />
          </Campo>
          <Campo etiqueta="Lugar">
            <Entrada value={lugar} onChange={(e) => setLugar(e.target.value)} placeholder="Online / dirección" />
          </Campo>
          <Campo etiqueta="Cupos">
            <Entrada type="number" min={2} max={256} value={cupos} onChange={(e) => setCupos(Number(e.target.value))} />
          </Campo>
        </div>
      )}

      {paso === 1 && (
        <div className="plantillas">
          {(plantillas.data ?? []).map((p) => (
            <button
              key={p.id}
              type="button"
              className={`plantilla${plantilla === p.id ? " plantilla--sel" : ""}`}
              onClick={() => setPlantilla(p.id)}
            >
              <b>{p.nombre}</b>
              <span>{p.descripcion}</span>
              <small>{p.etapas.map((e) => TIPOS[String(e.tipo)]).join(" → ")}</small>
            </button>
          ))}
          <p className="campo__ayuda">Después puedes agregar, quitar o configurar etapas en la pestaña Formato.</p>
        </div>
      )}

      {paso === 2 && (
        <div>
          <p className="campo__ayuda">
            Elige del catálogo ({elegidos.length}/{cupos}). El orden en que los eliges es su semilla. También puedes inscribir después o
            pegar una lista.
          </p>
          <Entrada placeholder="Buscar" value={filtro} onChange={(e) => setFiltro(e.target.value)} />
          <div className="chips-j">
            {visibles.map((j) => {
              const n = elegidos.indexOf(j.id);
              return (
                <button
                  key={j.id}
                  type="button"
                  className={`chip-j${n >= 0 ? " chip-j--sel" : ""}`}
                  onClick={() => setElegidos((x) => (n >= 0 ? x.filter((y) => y !== j.id) : x.length < cupos ? [...x, j.id] : x))}
                >
                  {n >= 0 && <b>{n + 1}</b>}
                  <Avatar nombre={j.apodo} tono={j.tono_efectivo} url={j.foto?.miniatura} tam={24} />
                  {j.apodo}
                </button>
              );
            })}
            {visibles.length === 0 && <span className="cab__sub">No hay jugadores en el catálogo todavía.</span>}
          </div>
        </div>
      )}

      <div className="acciones acciones--fin">
        {paso > 0 && <Boton onClick={() => setPaso(paso - 1)}>Atrás</Boton>}
        {paso < 2 ? (
          <Boton variante="primario" disabled={!titulo.trim()} onClick={() => setPaso(paso + 1)}>
            Siguiente
          </Boton>
        ) : (
          <Boton variante="primario" cargando={creando} onClick={crear}>
            Crear torneo
          </Boton>
        )}
      </div>
    </div>
  );
}
