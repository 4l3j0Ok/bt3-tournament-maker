import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { get, type S, type TorneoAdmin } from "../../api";
import { Boton, Cargando, Pestanas, copiar, useAvisos } from "../../ui";

type Tipo = "proximos" | "resultados" | "tabla";

export default function Compartir({ t }: { t: TorneoAdmin }) {
  const avisos = useAvisos();
  const [tipo, setTipo] = useState<Tipo>("proximos");
  const host = useQuery({ queryKey: ["host"], queryFn: () => get<{ host: string; publico: string }>("/host") });
  const mensaje = useQuery({
    queryKey: ["mensaje", t.id, tipo, t.actualizado],
    queryFn: () => get<S["Mensaje"]>(`/torneos/${t.id}/mensaje?tipo=${tipo}`),
  });
  const base = host.data?.publico || location.origin;
  const url = t.es_actual ? `${base}/` : `${base}/torneos/${t.slug}`;
  const ics = `${base}/api/public/torneos/${t.slug}/calendario.ics`;

  const copiarTexto = async (texto: string, que: string) => {
    await copiar(texto);
    avisos.ok(`${que} copiado.`);
  };

  return (
    <div className="columnas">
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Mensaje para el grupo</h2>
        <Pestanas<Tipo>
          valor={tipo}
          onCambio={setTipo}
          opciones={[
            ["proximos", "Próximos combates"],
            ["resultados", "Resultados"],
            ["tabla", "Tablas"],
          ]}
        />
        {mensaje.isPending ? <Cargando /> : <pre className="mensaje">{mensaje.data?.texto}</pre>}
        <div className="acciones">
          <Boton variante="primario" disabled={!mensaje.data} onClick={() => copiarTexto(mensaje.data?.texto ?? "", "Mensaje")}>
            Copiar
          </Boton>
          <a
            className="b b--normal"
            href={`https://wa.me/?text=${encodeURIComponent(mensaje.data?.texto ?? "")}`}
            target="_blank"
            rel="noopener"
          >
            Abrir en WhatsApp
          </a>
        </div>
        {!host.data?.publico && (
          <p className="campo__ayuda">Define BT3_URL_PUBLICA en la API para que el mensaje incluya el enlace público.</p>
        )}
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Enlaces</h2>
        <ul className="enlaces">
          <li>
            <span>Página pública</span>
            <code>{t.estado === "borrador" ? "Es un borrador: usa la vista previa" : url}</code>
            {t.estado !== "borrador" && (
              <Boton chico onClick={() => copiarTexto(url, "Enlace")}>
                Copiar
              </Boton>
            )}
          </li>
          <li>
            <span>Calendario (.ics)</span>
            <code>{ics}</code>
            <Boton chico onClick={() => copiarTexto(ics, "Enlace del calendario")}>
              Copiar
            </Boton>
          </li>
        </ul>
        <p className="campo__ayuda">
          Con el enlace del calendario, cada jugador puede suscribirse desde Google Calendar o el calendario del teléfono y ver las fechas
          actualizadas.
        </p>
        <h3 className="sub-a">Copia de seguridad del torneo</h3>
        <a className="b b--normal" href={`/api/admin/torneos/${t.id}/exportar`} download>
          Exportar JSON
        </a>
      </section>
    </div>
  );
}
