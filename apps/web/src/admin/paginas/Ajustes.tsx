import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { del, get, post, put, type S } from "../api";
import { Area, Boton, Campo, Cargando, Entrada, Insignia, Pestanas, Vacio, useAvisos, useConfirmar } from "../ui";

export function Actividad({ filas, torneoId }: { filas: S["AuditoriaFila"][]; torneoId?: number }) {
  const qc = useQueryClient();
  const avisos = useAvisos();
  if (filas.length === 0) return <Vacio>Sin actividad todavía.</Vacio>;
  async function deshacer(id: number) {
    try {
      await post(`/auditoria/${id}/deshacer`);
      avisos.ok("Cambio deshecho.");
      void qc.invalidateQueries();
    } catch (e) {
      avisos.error(e);
    }
  }
  return (
    <ul className="actividad">
      {filas.map((a) => (
        <li key={a.id} className={a.deshecho ? "deshecho" : ""}>
          <time>{new Date(a.cuando).toLocaleString("es-AR", { dateStyle: "short", timeStyle: "short" })}</time>
          <span>{a.resumen}</span>
          {a.deshacible && (torneoId == null || a.torneo_id === torneoId) && (
            <Boton chico variante="fantasma" onClick={() => deshacer(a.id)}>
              Deshacer
            </Boton>
          )}
          {a.deshecho && <Insignia tipo="gris">Deshecho</Insignia>}
        </li>
      ))}
    </ul>
  );
}

type Seccion = "cuenta" | "seguridad" | "sitio" | "respaldos" | "actividad";

export default function Ajustes() {
  const [seccion, setSeccion] = useState<Seccion>("cuenta");
  return (
    <div className="pagina-a">
      <header className="cab">
        <h1>Ajustes</h1>
      </header>
      <Pestanas<Seccion>
        valor={seccion}
        onCambio={setSeccion}
        opciones={[
          ["cuenta", "Cuenta"],
          ["seguridad", "Seguridad"],
          ["sitio", "Sitio"],
          ["respaldos", "Respaldos"],
          ["actividad", "Actividad"],
        ]}
      />
      {seccion === "cuenta" && <Cuenta />}
      {seccion === "seguridad" && <Seguridad />}
      {seccion === "sitio" && <SitioForm />}
      {seccion === "respaldos" && <Respaldos />}
      {seccion === "actividad" && <ActividadGlobal />}
    </div>
  );
}

function Cuenta() {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const yo = qc.getQueryData<S["Yo"]>(["yo"]);
  const [actual, setActual] = useState("");
  const [nueva, setNueva] = useState("");
  const [repetida, setRepetida] = useState("");
  const [usuario, setUsuario] = useState(yo?.usuario ?? "");
  const [claveUsuario, setClaveUsuario] = useState("");

  async function cambiarClave() {
    if (nueva !== repetida) return avisos.error("Las contraseñas no coinciden.");
    try {
      await post("/auth/clave", { actual, nueva });
      avisos.ok("Contraseña cambiada. Se cerraron las demás sesiones.");
      setActual("");
      setNueva("");
      setRepetida("");
    } catch (e) {
      avisos.error(e);
    }
  }

  function sugerir() {
    const caracteres = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789-_.!@#%+=";
    const valores = crypto.getRandomValues(new Uint32Array(22));
    const clave = Array.from(valores, (v) => caracteres[v % caracteres.length]).join("");
    setNueva(clave);
    setRepetida(clave);
    avisos.info("Contraseña aleatoria generada: guárdala en tu gestor de contraseñas antes de confirmar.");
  }

  async function cambiarUsuario() {
    try {
      const r = await post<S["Yo"]>("/auth/usuario", { usuario, clave: claveUsuario });
      qc.setQueryData(["yo"], r);
      setClaveUsuario("");
      avisos.ok("Usuario cambiado.");
    } catch (e) {
      avisos.error(e);
    }
  }

  return (
    <div className="columnas">
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Contraseña</h2>
        {yo && <p className="cab__sub">Último cambio: {new Date(yo.cambio_clave).toLocaleString("es-AR")}</p>}
        <Campo etiqueta="Contraseña actual">
          <Entrada type="password" autoComplete="current-password" value={actual} onChange={(e) => setActual(e.target.value)} />
        </Campo>
        <Campo etiqueta="Nueva contraseña" ayuda="Al menos 12 caracteres.">
          <Entrada type="text" autoComplete="new-password" value={nueva} onChange={(e) => setNueva(e.target.value)} spellCheck={false} />
        </Campo>
        <Campo etiqueta="Repetir">
          <Entrada type="text" autoComplete="new-password" value={repetida} onChange={(e) => setRepetida(e.target.value)} spellCheck={false} />
        </Campo>
        <div className="acciones">
          <Boton onClick={sugerir}>Generar una aleatoria</Boton>
          <Boton variante="primario" disabled={!actual || nueva.length < 12} onClick={cambiarClave}>
            Cambiar contraseña
          </Boton>
        </div>
      </section>
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Usuario</h2>
        <Campo etiqueta="Nombre de usuario" ayuda="Letras, números, punto, guion o guion bajo.">
          <Entrada value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" />
        </Campo>
        <Campo etiqueta="Confirma con tu contraseña">
          <Entrada type="password" value={claveUsuario} onChange={(e) => setClaveUsuario(e.target.value)} />
        </Campo>
        <Boton variante="primario" disabled={!claveUsuario || usuario === yo?.usuario} onClick={cambiarUsuario}>
          Cambiar usuario
        </Boton>
      </section>
    </div>
  );
}

function Seguridad() {
  const qc = useQueryClient();
  const avisos = useAvisos();
  const confirmar = useConfirmar();
  const yo = qc.getQueryData<S["Yo"]>(["yo"]);
  const sesiones = useQuery({ queryKey: ["sesiones"], queryFn: () => get<S["SesionInfo"][]>("/auth/sesiones") });
  const [totp, setTotp] = useState<S["TotpInicio"] | null>(null);
  const [codigo, setCodigo] = useState("");

  async function activar() {
    try {
      await post("/auth/totp/activar", { codigo });
      avisos.ok("Doble factor activado.");
      setTotp(null);
      setCodigo("");
      void qc.invalidateQueries({ queryKey: ["yo"] });
    } catch (e) {
      avisos.error(e);
    }
  }

  async function desactivar() {
    const c = prompt("Código actual de tu app para desactivar el doble factor:");
    if (!c) return;
    try {
      await post("/auth/totp/desactivar", { codigo: c });
      avisos.ok("Doble factor desactivado.");
      void qc.invalidateQueries({ queryKey: ["yo"] });
    } catch (e) {
      avisos.error(e);
    }
  }

  return (
    <div className="columnas">
      <section className="tarjeta-a">
        <h2 className="tarjeta-a__titulo">Doble factor (TOTP)</h2>
        {yo?.totp_activo ? (
          <>
            <p>
              <Insignia tipo="verde">Activo</Insignia> Al entrar se pide el código de tu app.
            </p>
            <Boton variante="peligro" onClick={desactivar}>
              Desactivar
            </Boton>
          </>
        ) : totp ? (
          <>
            <p className="campo__ayuda">Escanéalo con Google Authenticator, Aegis, 1Password… y escribe el código.</p>
            <div className="qr" dangerouslySetInnerHTML={{ __html: totp.qr_svg }} />
            <p className="campo__ayuda">
              Clave manual: <code>{totp.secreto}</code>
            </p>
            <Campo etiqueta="Código">
              <Entrada value={codigo} onChange={(e) => setCodigo(e.target.value)} inputMode="numeric" autoComplete="one-time-code" />
            </Campo>
            <Boton variante="primario" disabled={codigo.length < 6} onClick={activar}>
              Activar
            </Boton>
          </>
        ) : (
          <>
            <p className="campo__ayuda">Opcional: el panel ya solo responde por NetBird, pero suma una capa más.</p>
            <Boton onClick={async () => setTotp(await post<S["TotpInicio"]>("/auth/totp/iniciar").catch((e) => (avisos.error(e), null)))}>
              Configurar
            </Boton>
          </>
        )}
      </section>
      <section className="tarjeta-a">
        <header className="tarjeta-a__cab">
          <h2 className="tarjeta-a__titulo">Sesiones abiertas</h2>
          <Boton
            chico
            onClick={async () => {
              if (await confirmar({ titulo: "Cerrar las demás sesiones", si: "Cerrar" })) {
                await post("/auth/sesiones/cerrar-otras");
                void sesiones.refetch();
              }
            }}
          >
            Cerrar las demás
          </Boton>
        </header>
        {sesiones.isPending ? (
          <Cargando />
        ) : (
          <ul className="sesiones">
            {(sesiones.data ?? []).map((s) => (
              <li key={s.id}>
                <div>
                  <b>{s.actual ? "Esta sesión" : (s.agente ?? "Navegador").slice(0, 60)}</b>
                  <small>
                    {s.ip} · activa {new Date(s.ultima).toLocaleString("es-AR")}
                  </small>
                </div>
                {!s.actual && (
                  <Boton
                    chico
                    variante="fantasma"
                    onClick={async () => {
                      await del(`/auth/sesiones/${s.id}`);
                      void sesiones.refetch();
                    }}
                  >
                    Cerrar
                  </Boton>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function SitioForm() {
  const avisos = useAvisos();
  const q = useQuery({ queryKey: ["sitio"], queryFn: () => get<S["Sitio"]>("/sitio") });
  const [d, setD] = useState<S["Sitio"] | null>(null);
  if (q.isPending) return <Cargando />;
  const v = d ?? q.data!;
  return (
    <section className="tarjeta-a formulario">
      <h2 className="tarjeta-a__titulo">Datos del sitio</h2>
      <div className="rejilla">
        <Campo etiqueta="Nombre del sitio">
          <Entrada value={v.nombre} onChange={(e) => setD({ ...v, nombre: e.target.value })} />
        </Campo>
        <Campo etiqueta="Marca corta (logo)" ayuda="Hasta 12 caracteres.">
          <Entrada value={v.marca} maxLength={12} onChange={(e) => setD({ ...v, marca: e.target.value })} />
        </Campo>
        <Campo etiqueta="Descripción" ancho>
          <Entrada value={v.descripcion} onChange={(e) => setD({ ...v, descripcion: e.target.value })} />
        </Campo>
        <Campo etiqueta="Aviso legal (pie de página)" ancho>
          <Area value={v.legal} onChange={(e) => setD({ ...v, legal: e.target.value })} />
        </Campo>
        <Campo etiqueta="Enlace de descarga del juego" ayuda="Botón de /descargar (BT3Rebuild sin el juego). Vacío = sin botón." ancho>
          <Entrada type="url" value={v.descarga_url} maxLength={500} placeholder="https://…" onChange={(e) => setD({ ...v, descarga_url: e.target.value.trim() })} />
        </Campo>
        <Campo etiqueta="Discord de los creadores del port" ayuda="Se muestra en /descargar. Vacío = oculto." ancho>
          <Entrada type="url" value={v.discord_url} maxLength={500} placeholder="https://discord.gg/…" onChange={(e) => setD({ ...v, discord_url: e.target.value.trim() })} />
        </Campo>
      </div>
      <Boton
        variante="primario"
        disabled={!d}
        onClick={async () => {
          try {
            await put("/sitio", v);
            avisos.ok("Ajustes del sitio guardados.");
            setD(null);
            void q.refetch();
          } catch (e) {
            avisos.error(e);
          }
        }}
      >
        Guardar
      </Boton>
    </section>
  );
}

function Respaldos() {
  const avisos = useAvisos();
  const q = useQuery({ queryKey: ["respaldos"], queryFn: () => get<S["Respaldo"][]>("/respaldos") });
  const tam = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1e3)} KB`);
  return (
    <section className="tarjeta-a">
      <header className="tarjeta-a__cab">
        <h2 className="tarjeta-a__titulo">Respaldos de la base</h2>
        <Boton
          variante="primario"
          onClick={async () => {
            try {
              await post("/respaldos");
              avisos.ok("Respaldo creado.");
              void q.refetch();
            } catch (e) {
              avisos.error(e);
            }
          }}
        >
          Crear respaldo ahora
        </Boton>
      </header>
      <p className="campo__ayuda">
        Se hace uno automático por día (se conservan 14) y otro antes de borrar o regenerar algo con resultados. Las imágenes viven aparte,
        en la carpeta media del volumen.
      </p>
      {q.isPending ? (
        <Cargando />
      ) : (q.data ?? []).length === 0 ? (
        <Vacio>Todavía no hay respaldos.</Vacio>
      ) : (
        <ul className="sesiones">
          {(q.data ?? []).map((r) => (
            <li key={r.nombre}>
              <div>
                <b>{r.nombre}</b>
                <small>
                  {new Date(r.creado).toLocaleString("es-AR")} · {tam(r.bytes)}
                </small>
              </div>
              <div className="acciones">
                <a className="b b--normal b--chico" href={`/api/admin/respaldos/${r.nombre}`} download>
                  Descargar
                </a>
                <Boton
                  chico
                  variante="fantasma"
                  onClick={async () => {
                    await del(`/respaldos/${r.nombre}`);
                    void q.refetch();
                  }}
                >
                  Borrar
                </Boton>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ActividadGlobal() {
  const q = useQuery({ queryKey: ["auditoria"], queryFn: () => get<S["AuditoriaFila"][]>("/auditoria?limite=300") });
  return <section className="tarjeta-a">{q.isPending ? <Cargando /> : <Actividad filas={q.data ?? []} />}</section>;
}
