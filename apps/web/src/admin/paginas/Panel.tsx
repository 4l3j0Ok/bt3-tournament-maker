import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { ESTADOS, get, type S } from "../api";
import { FilaPartido } from "../componentes/Resultado";
import { Cargando, Insignia, Vacio } from "../ui";
import { Actividad } from "./Ajustes";

export default function Panel() {
  const q = useQuery({ queryKey: ["panel"], queryFn: () => get<S["Panel"]>("/panel"), refetchInterval: 30_000 });
  if (q.isPending) return <Cargando />;
  if (q.isError) return <p className="error-a">{q.error.message}</p>;
  const { actual, calculo } = q.data;
  const jug = new Map((calculo?.participantes ?? []).map((p) => [p.id, p]));
  const partidos = new Map((calculo?.partidos ?? []).map((p) => [p.id, p]));
  const zona = calculo?.torneo.zona_horaria ?? "America/Argentina/Buenos_Aires";
  const porJugar = calculo
    ? [...calculo.en_vivo, ...calculo.proximos.filter((id) => !calculo.en_vivo.includes(id)), ...calculo.por_programar].slice(0, 10)
    : [];

  return (
    <div className="pagina-a">
      <header className="cab">
        <div>
          <h1>Panel</h1>
          <p className="cab__sub">
            {q.data.torneos} torneos · {q.data.jugadores} jugadores · {q.data.borradores} borradores
          </p>
        </div>
        <Link className="b b--primario" to="/torneos?nuevo=1">
          Nuevo torneo
        </Link>
      </header>

      {!actual || !calculo ? (
        <Vacio>
          <p>No hay un torneo actual: la portada pública muestra el historial.</p>
          <Link to="/torneos">Elige o crea uno en Torneos</Link>
        </Vacio>
      ) : (
        <>
          <section className="tarjeta-a destacada">
            <div className="destacada__info">
              <p className="destacada__kicker">Torneo actual · {ESTADOS[actual.estado]}</p>
              <h2>{actual.titulo}</h2>
              <p>{calculo.fase_texto}</p>
              <div className="barra-avance" aria-label={`${calculo.jugados} de ${calculo.total} combates`}>
                <span style={{ width: `${calculo.total ? (calculo.jugados / calculo.total) * 100 : 0}%` }} />
              </div>
              <p className="cab__sub">
                {calculo.jugados}/{calculo.total} combates · {actual.inscritos}/{actual.cupos} inscritos
              </p>
            </div>
            <div className="acciones">
              <Link className="b b--primario" to={`/torneos/${actual.id}/partidos`}>
                Cargar resultados
              </Link>
              <Link className="b b--normal" to={`/torneos/${actual.id}`}>
                Gestionar
              </Link>
            </div>
          </section>

          {calculo.invalidos.length > 0 && (
            <div className="alerta">
              Hay {calculo.invalidos.length} resultado(s) para revisar: cambió quién jugaba ese cruce.{" "}
              <Link to={`/torneos/${actual.id}/partidos`}>Revisarlos</Link>
            </div>
          )}

          <section className="tarjeta-a">
            <h2 className="tarjeta-a__titulo">Por jugar</h2>
            {porJugar.length === 0 ? (
              <Vacio>No hay combates listos para jugarse.</Vacio>
            ) : (
              <div className="lista-p">
                {porJugar.map((id) => {
                  const p = partidos.get(id);
                  return p ? <FilaPartido key={id} partido={p} jug={jug} zona={zona} torneoId={actual.id} /> : null;
                })}
              </div>
            )}
          </section>

          {calculo.campeon != null && (
            <section className="tarjeta-a">
              <h2 className="tarjeta-a__titulo">Podio</h2>
              <p>
                <Insignia tipo="oro">🏆 {jug.get(calculo.campeon)?.nombre}</Insignia>{" "}
                {calculo.subcampeon != null && <Insignia>2.º {jug.get(calculo.subcampeon)?.nombre}</Insignia>}{" "}
                {calculo.tercero != null && <Insignia>3.º {jug.get(calculo.tercero)?.nombre}</Insignia>}
              </p>
            </section>
          )}
        </>
      )}

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Actividad reciente</h2>
        <Actividad filas={q.data.ultimos} />
      </section>
    </div>
  );
}
