import { useState } from "react";
import { aLocal, deLocal, del, patch, type TorneoAdmin } from "../../api";
import { SelectorUbicacion } from "../../componentes/SelectorUbicacion";
import { SelectorZona } from "../../componentes/SelectorZona";
import { SubirImagen } from "../../componentes/SubirImagen";
import { Area, Boton, Campo, Entrada, Interruptor } from "../../ui";
import { useAccionTorneo } from "../Torneo";

const TEXTOS: [keyof TorneoAdmin["textos"], string, string?, boolean?][] = [
  ["anuncio", "Anuncio destacado", "Franja arriba de todo. Déjalo vacío para ocultarla.", true],
  ["boton_inscripcion", "Texto del botón de inscripción"],
  ["inscritos_titulo", "Título de «Inscritos»"],
  ["inscritos_intro", "Introducción de «Inscritos»", undefined, true],
  ["combates_titulo", "Título de «Combates»"],
  ["combates_intro", "Introducción de «Combates»", undefined, true],
  ["formato_titulo", "Título de «Formato»"],
  ["formato_intro", "Introducción de «Formato»", undefined, true],
  ["pie", "Nota del pie de página", undefined, true],
];

const SECCIONES: [keyof TorneoAdmin["secciones"], string][] = [
  ["cuenta_regresiva", "Cuenta regresiva"],
  ["inscritos", "Inscritos"],
  ["etapas", "Grupos y llaves"],
  ["combates", "Combates"],
  ["formato", "Formato y reglas"],
];

export default function Datos({ t }: { t: TorneoAdmin }) {
  const accion = useAccionTorneo(t.id);
  const [d, setD] = useState({
    titulo: t.titulo,
    kicker: t.kicker,
    subtitulo: t.subtitulo ?? "",
    slug: t.slug,
    fecha: aLocal(t.fecha_inicio, t.zona_horaria),
    zona: t.zona_horaria,
    lugar: t.lugar ?? "",
    cupos: t.cupos,
    url: t.inscripcion_url ?? "",
  });
  const [textos, setTextos] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(t.textos).map(([k, v]) => [k, (v as string | null) ?? ""])),
  );
  const [punto, setPunto] = useState<[number, number] | null>(
    t.latitud != null && t.longitud != null ? [t.latitud, t.longitud] : null,
  );
  const [secciones, setSecciones] = useState(t.secciones);
  const [reglas, setReglas] = useState(t.reglas.join("\n"));
  const [guardando, setGuardando] = useState(false);

  async function guardar() {
    setGuardando(true);
    await accion(
      () =>
        patch(`/torneos/${t.id}`, {
          titulo: d.titulo,
          kicker: d.kicker,
          subtitulo: d.subtitulo || null,
          slug: d.slug,
          fecha_inicio: deLocal(d.fecha, d.zona),
          zona_horaria: d.zona,
          lugar: d.lugar || null,
          latitud: punto?.[0] ?? null,
          longitud: punto?.[1] ?? null,
          cupos: d.cupos,
          inscripcion_url: d.url,
          textos: Object.fromEntries(Object.entries(textos).map(([k, v]) => [k, v.trim() || null])),
          secciones,
          reglas: reglas.split("\n"),
        }),
      "Cambios guardados. El sitio ya los muestra.",
    );
    setGuardando(false);
  }

  const cambiar = (k: keyof typeof d) => (e: { target: { value: string } }) =>
    setD({ ...d, [k]: k === "cupos" ? Number(e.target.value) : e.target.value });

  return (
    <div className="formulario">
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Datos principales</h2>
        <div className="rejilla">
          <Campo etiqueta="Kicker (línea sobre el título)">
            <Entrada value={d.kicker} onChange={cambiar("kicker")} />
          </Campo>
          <Campo etiqueta="Título">
            <Entrada value={d.titulo} onChange={cambiar("titulo")} />
          </Campo>
          <Campo etiqueta="Subtítulo" ancho>
            <Entrada value={d.subtitulo} onChange={cambiar("subtitulo")} />
          </Campo>
          <Campo etiqueta="Dirección (URL)" ayuda={`/torneos/${d.slug}`}>
            <Entrada value={d.slug} onChange={cambiar("slug")} pattern="[a-z0-9-]+" />
          </Campo>
          <Campo etiqueta="Cupos">
            <Entrada type="number" min={2} max={256} value={d.cupos} onChange={cambiar("cupos")} />
          </Campo>
          <Campo etiqueta="Fecha de inicio" ayuda="Sin fecha, no hay cuenta regresiva inicial.">
            <Entrada type="datetime-local" value={d.fecha} onChange={cambiar("fecha")} />
          </Campo>
          <Campo etiqueta="Zona horaria">
            <SelectorZona valor={d.zona} onCambio={(zona) => setD({ ...d, zona })} />
          </Campo>
          <Campo etiqueta="Lugar">
            <Entrada value={d.lugar} onChange={cambiar("lugar")} />
          </Campo>
          <Campo etiqueta="Enlace de inscripción" ayuda="Activa el botón «Inscribirme» mientras haya cupos (WhatsApp, formulario…).">
            <Entrada type="url" value={d.url} onChange={cambiar("url")} placeholder="https://wa.me/…" />
          </Campo>
        </div>
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Ubicación en el mapa</h2>
        <SelectorUbicacion valor={punto} onCambio={setPunto} />
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Portada</h2>
        <div className="portada-a">
          {t.portada ? <img src={t.portada.miniatura} alt="" /> : <div className="portada-a__vacia">Arte por defecto de Sparking! Zero</div>}
          <div className="acciones">
            <SubirImagen<TorneoAdmin>
              ruta={`/torneos/${t.id}/portada`}
              aspecto={16 / 9}
              titulo="Imagen de portada"
              texto={t.portada ? "Cambiar portada" : "Subir portada"}
              alSubir={(r) => accion(async () => r)}
            />
            {t.portada && (
              <Boton chico onClick={() => accion(() => del(`/torneos/${t.id}/portada`), "Portada quitada.")}>
                Volver a la de por defecto
              </Boton>
            )}
          </div>
          <p className="campo__ayuda">Ideal 3840×2160 o más. Se generan versiones de 1280 a 3840 px.</p>
        </div>
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Secciones visibles</h2>
        <div className="interruptores">
          {SECCIONES.map(([k, texto]) => (
            <Interruptor key={k} etiqueta={texto} valor={secciones[k]} onCambio={(v) => setSecciones({ ...secciones, [k]: v })} />
          ))}
        </div>
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Textos del sitio</h2>
        <div className="rejilla">
          {TEXTOS.map(([k, etiqueta, ayuda, largo]) => (
            <Campo key={k} etiqueta={etiqueta} ayuda={ayuda} ancho={largo}>
              {largo ? (
                <Area value={textos[k] ?? ""} onChange={(e) => setTextos({ ...textos, [k]: e.target.value })} rows={2} />
              ) : (
                <Entrada value={textos[k] ?? ""} onChange={(e) => setTextos({ ...textos, [k]: e.target.value })} />
              )}
            </Campo>
          ))}
        </div>
        <p className="campo__ayuda">Los títulos e introducciones de cada etapa se editan en la pestaña Formato.</p>
      </section>

      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Reglas</h2>
        <Campo etiqueta="Una regla por línea" ancho>
          <Area value={reglas} onChange={(e) => setReglas(e.target.value)} rows={6} />
        </Campo>
      </section>

      <div className="barra-guardar">
        <Boton variante="primario" cargando={guardando} onClick={guardar}>
          Guardar cambios
        </Boton>
      </div>
    </div>
  );
}
