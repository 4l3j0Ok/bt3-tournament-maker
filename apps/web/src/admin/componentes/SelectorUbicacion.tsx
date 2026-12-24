import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import { crearMapa, pin, type Punto } from "../../lib/mapa";
import { Boton, Entrada } from "../ui";

const SIN_PUNTO: Punto = [-34.6037, -58.3816];

/** Acepta «-34.6, -58.4» o un enlace largo de Google Maps. */
function leerCoordenadas(texto: string): Punto | null {
  const m =
    texto.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/) ??
    texto.match(/(?:@|[?&](?:q|query)=|^\s*)(-?\d+\.\d+)(?:,|%2C)\s*(-?\d+\.\d+)/);
  if (!m) return null;
  const punto: Punto = [Number(m[1]), Number(m[2])];
  return Math.abs(punto[0]) <= 90 && Math.abs(punto[1]) <= 180 ? punto : null;
}

export function SelectorUbicacion({ valor, onCambio }: { valor: Punto | null; onCambio: (p: Punto | null) => void }) {
  const caja = useRef<HTMLDivElement>(null);
  const mapa = useRef<L.Map | null>(null);
  const marca = useRef<L.Marker | null>(null);
  const cambio = useRef(onCambio);
  cambio.current = onCambio;
  const [busqueda, setBusqueda] = useState("");
  const [aviso, setAviso] = useState("");
  const [buscando, setBuscando] = useState(false);

  const elegir = (lat: number, lng: number) => cambio.current([Number(lat.toFixed(6)), Number(lng.toFixed(6))]);

  useEffect(() => {
    const m = crearMapa(caja.current!, valor ?? SIN_PUNTO, valor ? 16 : 11);
    m.on("click", (e) => {
      const p = e.latlng.wrap();
      elegir(p.lat, p.lng);
    });
    mapa.current = m;
    return () => {
      m.remove();
      mapa.current = null;
      marca.current = null;
    };
  }, []);

  useEffect(() => {
    const m = mapa.current;
    if (!m) return;
    if (!valor) {
      marca.current?.remove();
      marca.current = null;
      return;
    }
    if (marca.current) marca.current.setLatLng(valor);
    else {
      marca.current = L.marker(valor, { icon: pin, draggable: true }).addTo(m);
      marca.current.on("dragend", () => {
        const p = marca.current!.getLatLng().wrap();
        elegir(p.lat, p.lng);
      });
    }
    m.setView(valor, Math.max(m.getZoom(), 15));
  }, [valor?.[0], valor?.[1]]);

  async function buscar() {
    const texto = busqueda.trim();
    if (!texto || buscando) return;
    setAviso("");
    const directo = leerCoordenadas(texto);
    if (directo) return elegir(...directo);
    setBuscando(true);
    try {
      const r = await fetch(`https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(texto)}`);
      const [sitio] = (await r.json()) as { lat: string; lon: string; display_name: string }[];
      if (sitio) {
        elegir(Number(sitio.lat), Number(sitio.lon));
        setAviso(`Encontrado: ${sitio.display_name}`);
      } else setAviso("No se encontró. Prueba con calle, número y ciudad, o toca el mapa.");
    } catch {
      setAviso("No se pudo buscar. Puedes tocar el mapa o pegar las coordenadas.");
    }
    setBuscando(false);
  }

  return (
    <div style={{ display: "grid", gap: "0.6rem" }}>
      <div className="acciones">
        <Entrada
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), buscar())}
          placeholder="Dirección, coordenadas o enlace de Google Maps"
          aria-label="Buscar ubicación"
          style={{ flex: "1 1 260px" }}
        />
        <Boton chico cargando={buscando} onClick={buscar}>
          Buscar
        </Boton>
        {valor && (
          <Boton chico onClick={() => onCambio(null)}>
            Quitar ubicación
          </Boton>
        )}
      </div>
      {aviso && <p className="campo__ayuda">{aviso}</p>}
      <div ref={caja} className="mapa" />
      <p className="campo__ayuda">
        {valor ? `${valor[0]}, ${valor[1]}. Arrastra el pin para ajustar.` : "Sin ubicación. Toca el mapa para marcarla."} Solo se
        muestra en las invitaciones.
      </p>
    </div>
  );
}
