import { useQuery, useQueryClient } from "@tanstack/react-query";
import { get, post, type TorneoAdmin } from "../../api";
import { Boton, Cargando, useAvisos, useConfirmar } from "../../ui";

type Solicitud = {
  id: number; apodo: string; contacto: string; origen: string; bio: string | null;
  personaje: string | null; foto: { url: string } | null; estado: string; creada: string;
};

export default function Solicitudes({ t }: { t: TorneoAdmin }) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const confirmar = useConfirmar();
  const q = useQuery({ queryKey: ["solicitudes", t.id], queryFn: () => get<Solicitud[]>(`/torneos/${t.id}/solicitudes`) });
  async function decidir(s: Solicitud, decision: "confirmar" | "rechazar") {
    const si = await confirmar({
      titulo: `${decision === "confirmar" ? "Confirmar" : "Rechazar"} a ${s.apodo}`,
      texto: decision === "confirmar" ? "Al confirmar quedará inscrito. Avísale usando el contacto que dejó." : "La solicitud quedará rechazada. Si quieres avisarle, usa el contacto que dejó.",
      si: decision === "confirmar" ? "Confirmar e inscribir" : "Rechazar",
    });
    if (!si) return;
    try {
      await post(`/solicitudes/${s.id}/${decision}`);
      await qc.invalidateQueries({ queryKey: ["solicitudes", t.id] });
      await qc.invalidateQueries({ queryKey: ["torneo", t.id] });
      avisos.ok("Solicitud revisada. Recuerda avisarle personalmente.");
    } catch (e) { avisos.error(e); }
  }
  if (q.isPending) return <Cargando />;
  if (q.isError) return <p className="error-a">{q.error.message}</p>;
  return <section>
    <h2>Solicitudes de inscripción</h2>
    <p>Revisa las respuestas. Al confirmar se inscribe al jugador; debes avisarle tú por el contacto indicado.</p>
    {!q.data.length && <p>Todavía no hay solicitudes.</p>}
    {q.data.map(s => <article key={s.id} style={{ borderBottom: "1px solid #687488", padding: "1.5rem 0" }}>
      <h3>{s.apodo} · {s.estado}</h3>
      <p><strong>Contacto:</strong> {s.contacto}</p>
      <p><strong>Cómo conoció el torneo:</strong> {s.origen}</p>
      <p><strong>Personaje:</strong> {s.personaje ?? "Decidir después"}</p>
      {s.bio && <p><strong>Presentación:</strong> {s.bio}</p>}
      {s.foto && <img src={s.foto.url} alt={`Foto de ${s.apodo}`} width="96" />}
      <p>Recibida: {new Date(s.creada).toLocaleString("es-AR")}</p>
      {s.estado === "pendiente" && <div className="acciones"><Boton variante="primario" onClick={() => decidir(s, "confirmar")}>Confirmar e inscribir</Boton><Boton onClick={() => decidir(s, "rechazar")}>Rechazar</Boton></div>}
    </article>)}
  </section>;
}
