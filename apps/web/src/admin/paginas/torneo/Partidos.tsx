import { useState } from "react";
import { deLocal, post, type Partido, type TorneoAdmin } from "../../api";
import { FilaPartido, nombreLado } from "../../componentes/Resultado";
import { Boton, Campo, Entrada, Modal, Pestanas, Vacio } from "../../ui";
import { useAccionTorneo } from "../Torneo";

type Filtro = "jugar" | "todos" | "jugados" | "revisar";

export default function Partidos({ t }: { t: TorneoAdmin }) {
  const c = t.calculo;
  const accion = useAccionTorneo(t.id);
  const jug = new Map(c.participantes.map((p) => [p.id, p]));
  const [filtro, setFiltro] = useState<Filtro>(c.invalidos.length ? "revisar" : "jugar");
  const [etapaId, setEtapaId] = useState<number | "todas">("todas");
  const [programando, setProgramando] = useState(false);
  const [elegidos, setElegidos] = useState<number[]>([]);
  const [inicio, setInicio] = useState("");
  const [intervalo, setIntervalo] = useState(30);

  const pasa = (p: Partido) => {
    if (etapaId !== "todas" && p.etapa_id !== etapaId) return false;
    if (filtro === "jugar") return p.estado === "listo" || (p.estado === "pendiente" && !p.a.provisional && !p.b.provisional && (p.a.jugador != null || p.b.jugador != null));
    if (filtro === "jugados") return p.estado === "jugado" || p.estado === "wo";
    if (filtro === "revisar") return p.estado === "invalido";
    return p.estado !== "no_necesario" && !(p.estado === "bye" && p.a.bye && p.b.bye);
  };

  const grupos: { titulo: string; partidos: Partido[] }[] = [];
  for (const etapa of c.etapas) {
    const ids = etapa.grupos.length ? etapa.grupos.flatMap((g) => g.partidos) : etapa.rondas.flatMap((r) => r.partidos);
    const porClave = new Map<string, Partido[]>();
    for (const id of ids) {
      const p = c.partidos.find((x) => x.id === id);
      if (!p || !pasa(p)) continue;
      const clave = `${etapa.nombre} · ${p.grupo ? `Grupo ${p.grupo}` : p.ronda_nombre}`;
      porClave.set(clave, [...(porClave.get(clave) ?? []), p]);
    }
    for (const [titulo, partidos] of porClave) grupos.push({ titulo, partidos });
  }
  const total = grupos.reduce((n, g) => n + g.partidos.length, 0);
  const sinFecha = c.partidos.filter((p) => p.estado === "listo" && !p.fecha);

  async function programar() {
    const iso = deLocal(inicio, t.zona_horaria);
    if (!iso) return;
    const ok = await accion(
      () => post(`/torneos/${t.id}/programar`, { partidos: elegidos, inicio: iso, intervalo_min: intervalo }),
      `${elegidos.length} partidos programados.`,
    );
    if (ok) {
      setProgramando(false);
      setElegidos([]);
    }
  }

  return (
    <div>
      <div className="barra-filtros">
        <Pestanas<Filtro>
          valor={filtro}
          onCambio={setFiltro}
          opciones={[
            ["jugar", "Por jugar"],
            ["jugados", "Jugados", c.jugados],
            ["revisar", "Revisar", c.invalidos.length],
            ["todos", "Todos"],
          ]}
        />
        {c.etapas.length > 1 && (
          <select className="entrada entrada--chica" value={etapaId} onChange={(e) => setEtapaId(e.target.value === "todas" ? "todas" : Number(e.target.value))}>
            <option value="todas">Todas las etapas</option>
            {c.etapas.map((e) => (
              <option key={e.id} value={e.id}>
                {e.nombre}
              </option>
            ))}
          </select>
        )}
        {sinFecha.length > 0 && (
          <Boton
            chico
            onClick={() => {
              setElegidos(sinFecha.map((p) => p.id));
              setProgramando(true);
            }}
          >
            Programar {sinFecha.length} sin fecha
          </Boton>
        )}
      </div>

      {c.etapas.every((e) => !e.generada) ? (
        <Vacio>Todavía no hay partidos: genera la primera etapa en la pestaña Formato.</Vacio>
      ) : total === 0 ? (
        <Vacio>{filtro === "revisar" ? "No hay resultados para revisar." : "No hay partidos con este filtro."}</Vacio>
      ) : (
        grupos.map((g) => (
          <section key={g.titulo} className="bloque-p">
            <h3>{g.titulo}</h3>
            <div className="lista-p">
              {g.partidos.map((p) => (
                <FilaPartido key={p.id} partido={p} jug={jug} zona={t.zona_horaria} torneoId={t.id} />
              ))}
            </div>
          </section>
        ))
      )}

      <Modal abierto={programando} titulo="Programar partidos" onCerrar={() => setProgramando(false)}>
        <p className="campo__ayuda">Se asignan en orden, uno tras otro, con el intervalo que elijas. Destilda los que no quieras programar.</p>
        <ul className="lista-check">
          {sinFecha.map((p) => (
            <li key={p.id}>
              <label>
                <input
                  type="checkbox"
                  checked={elegidos.includes(p.id)}
                  onChange={(e) => setElegidos((x) => (e.target.checked ? [...x, p.id] : x.filter((y) => y !== p.id)))}
                />
                {p.titulo}: {nombreLado(p, "a", jug)} vs {nombreLado(p, "b", jug)}
              </label>
            </li>
          ))}
        </ul>
        <div className="rejilla">
          <Campo etiqueta="Primer partido">
            <Entrada type="datetime-local" value={inicio} onChange={(e) => setInicio(e.target.value)} />
          </Campo>
          <Campo etiqueta="Minutos entre partidos">
            <Entrada type="number" min={0} max={1440} value={intervalo} onChange={(e) => setIntervalo(Number(e.target.value))} />
          </Campo>
        </div>
        <div className="acciones acciones--fin">
          <Boton onClick={() => setProgramando(false)}>Cancelar</Boton>
          <Boton variante="primario" disabled={!inicio || elegidos.length === 0} onClick={programar}>
            Programar {elegidos.length}
          </Boton>
        </div>
      </Modal>
    </div>
  );
}
