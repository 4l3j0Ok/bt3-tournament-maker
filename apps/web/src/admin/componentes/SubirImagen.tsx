import { useState } from "react";
import Cropper, { type Area } from "react-easy-crop";
import { api } from "../api";
import { Boton, Modal, useAvisos } from "../ui";

/** Elige una imagen, la recorta en el navegador (solo calcula la zona) y la sube. El servidor recorta y recodifica. */
export function SubirImagen<T>({
  ruta,
  aspecto,
  titulo,
  texto = "Subir imagen",
  alSubir,
  redondo,
}: {
  ruta: string;
  aspecto: number;
  titulo: string;
  texto?: string;
  alSubir: (r: T) => void;
  redondo?: boolean;
}) {
  const avisos = useAvisos();
  const [archivo, setArchivo] = useState<File | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [area, setArea] = useState<Area | null>(null);
  const [subiendo, setSubiendo] = useState(false);

  function elegir(f: File | undefined) {
    if (!f) return;
    if (f.size > 12 * 1024 * 1024) {
      avisos.error("La imagen pesa más de 12 MB.");
      return;
    }
    setArchivo(f);
    setUrl(URL.createObjectURL(f));
    setZoom(1);
    setCrop({ x: 0, y: 0 });
  }

  function cerrar() {
    if (url) URL.revokeObjectURL(url);
    setArchivo(null);
    setUrl(null);
  }

  async function subir() {
    if (!archivo) return;
    const datos = new FormData();
    datos.append("archivo", archivo);
    if (area) {
      datos.append("x", String(area.x));
      datos.append("y", String(area.y));
      datos.append("ancho", String(area.width));
      datos.append("alto", String(area.height));
    }
    setSubiendo(true);
    try {
      const r = await api<T>("POST", ruta, datos);
      alSubir(r);
      avisos.ok("Imagen actualizada.");
      cerrar();
    } catch (e) {
      avisos.error(e);
    } finally {
      setSubiendo(false);
    }
  }

  return (
    <>
      <label className="b b--normal b--chico subir">
        {texto}
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp,image/avif,image/gif"
          onChange={(e) => {
            elegir(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
      </label>
      <Modal abierto={Boolean(url)} titulo={titulo} onCerrar={cerrar} grande>
        {url && (
          <div className="recorte">
            <div className="recorte__area">
              <Cropper
                image={url}
                crop={crop}
                zoom={zoom}
                aspect={aspecto}
                cropShape={redondo ? "round" : "rect"}
                onCropChange={setCrop}
                onZoomChange={setZoom}
                onCropComplete={(_, px) => setArea(px)}
              />
            </div>
            <label className="recorte__zoom">
              Zoom
              <input type="range" min={1} max={4} step={0.05} value={zoom} onChange={(e) => setZoom(Number(e.target.value))} />
            </label>
            <p className="campo__ayuda">
              Arrastra para encuadrar. Se guarda como WebP, sin metadatos (EXIF ni ubicación).
            </p>
            <div className="acciones acciones--fin">
              <Boton onClick={cerrar}>Cancelar</Boton>
              <Boton variante="primario" cargando={subiendo} onClick={subir}>
                Guardar imagen
              </Boton>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}
