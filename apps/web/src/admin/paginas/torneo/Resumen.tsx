import { Link } from "react-router";
import { TIPOS, type TorneoAdmin } from "../../api";
import { Insignia } from "../../ui";
import { Actividad } from "../Ajustes";
import { useQuery } from "@tanstack/react-query";
import { get, type S } from "../../api";

export default function Resumen({ t }: { t: TorneoAdmin }) {
  const c = t.calculo;
  const jug = new Map(c.participantes.map((p) => [p.id, p]));
  const auditoria = useQuery({
    queryKey: ["auditoria", t.id],
    queryFn: () => get<S["AuditoriaFila"][]>(`/torneos/${t.id}/auditoria?limite=15`),
  });
  const primera = t.etapas[0];
  const pasos: [boolean, string, string][] = [
    [t.etapas.length > 0, "Definir el formato", "formato"],
    [t.inscripciones.length >= 2, `Inscribir jugadores (${t.inscripciones.length}/${t.cupos})`, "inscritos"],
    [Boolean(primera?.generada), "Generar la primera etapa (sorteo o cuadro)", "formato"],
    [t.estado === "en_curso" || t.estado === "finalizado", "Empezar el torneo", ""],
    [t.es_actual, "Mostrarlo en la portada", ""],
    [c.proximos.length > 0 || c.jugados > 0, "Programar fechas de los combates", "partidos"],
    [c.campeon != null, "Coronar al campeón", "partidos"],
  ];
  const siguiente = pasos.findIndex(([hecho]) => !hecho);

  return (
    <div className="columnas">
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Pasos</h2>
        <ol className="checklist">
          {pasos.map(([hecho, texto, ruta], i) => (
            <li key={texto} className={hecho ? "hecho" : i === siguiente ? "actual" : ""}>
              <span className="checklist__marca">{hecho ? "✓" : i + 1}</span>
              {ruta && !hecho ? <Link to={ruta}>{texto}</Link> : <span>{texto}</span>}
            </li>
          ))}
        </ol>
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Etapas</h2>
        {c.etapas.length === 0 && <p className="cab__sub">Sin etapas todavía.</p>}
        <ul className="etapas-res">
          {c.etapas.map((e) => (
            <li key={e.id}>
              <div>
                <b>{e.nombre}</b>
                <small>{TIPOS[e.tipo]}</small>
              </div>
              <div className="etapas-res__der">
                <span>
                  {e.jugados}/{e.total}
                </span>
                <Insignia tipo={e.estado === "completa" ? "verde" : e.estado === "en_curso" ? "azul" : "gris"}>
                  {!e.generada ? "Sin generar" : e.estado === "completa" ? "Completa" : e.estado === "en_curso" ? "En curso" : "Pendiente"}
                </Insignia>
              </div>
            </li>
          ))}
        </ul>
        {c.campeon != null && (
          <p className="podio">
            🏆 <b>{jug.get(c.campeon)?.nombre}</b>
            {c.subcampeon != null && <> · 2.º {jug.get(c.subcampeon)?.nombre}</>}
            {c.tercero != null && <> · 3.º {jug.get(c.tercero)?.nombre}</>}
          </p>
        )}
      </section>

      <section className="tarjeta-a columnas__ancha">
        <h2 className="tarjeta-a__titulo">Historial de cambios</h2>
        <Actividad filas={auditoria.data ?? []} torneoId={t.id} />
      </section>
    </div>
  );
}
