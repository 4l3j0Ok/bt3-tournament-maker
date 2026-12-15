import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from "react";
import { ErrorApi } from "./api";

// ── avisos ─────────────────────────────────────────────────────────────────
type Aviso = { id: number; texto: string; tipo: "ok" | "error" | "info"; accion?: { texto: string; hacer: () => void } };
const AvisosCtx = createContext<(a: Omit<Aviso, "id">) => void>(() => {});

export function AvisosProvider({ children }: { children: ReactNode }) {
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const avisar = useCallback((a: Omit<Aviso, "id">) => {
    const id = Date.now() + Math.random();
    setAvisos((x) => [...x.slice(-3), { ...a, id }]);
    setTimeout(() => setAvisos((x) => x.filter((y) => y.id !== id)), a.accion ? 9000 : 4500);
  }, []);
  return (
    <AvisosCtx.Provider value={avisar}>
      {children}
      <div className="avisos" role="status" aria-live="polite">
        {avisos.map((a) => (
          <div key={a.id} className={`aviso-a aviso-a--${a.tipo}`}>
            <span>{a.texto}</span>
            {a.accion && (
              <button
                type="button"
                onClick={() => {
                  a.accion?.hacer();
                  setAvisos((x) => x.filter((y) => y.id !== a.id));
                }}
              >
                {a.accion.texto}
              </button>
            )}
          </div>
        ))}
      </div>
    </AvisosCtx.Provider>
  );
}

export function useAvisos() {
  const avisar = useContext(AvisosCtx);
  return {
    ok: (texto: string, accion?: Aviso["accion"]) => avisar({ texto, tipo: "ok", accion }),
    info: (texto: string) => avisar({ texto, tipo: "info" }),
    error: (e: unknown) => avisar({ texto: e instanceof Error ? e.message : String(e), tipo: "error" }),
  };
}

// ── confirmación ───────────────────────────────────────────────────────────
type Pregunta = { titulo: string; texto?: ReactNode; si?: string; peligro?: boolean; resolver: (v: boolean) => void };
const ConfirmarCtx = createContext<(p: Omit<Pregunta, "resolver">) => Promise<boolean>>(async () => false);

export function ConfirmarProvider({ children }: { children: ReactNode }) {
  const [pregunta, setPregunta] = useState<Pregunta | null>(null);
  const confirmar = useCallback(
    (p: Omit<Pregunta, "resolver">) => new Promise<boolean>((resolver) => setPregunta({ ...p, resolver })),
    [],
  );
  const cerrar = (v: boolean) => {
    pregunta?.resolver(v);
    setPregunta(null);
  };
  return (
    <ConfirmarCtx.Provider value={confirmar}>
      {children}
      <Modal abierto={Boolean(pregunta)} titulo={pregunta?.titulo ?? ""} onCerrar={() => cerrar(false)} chico>
        {pregunta?.texto && <div className="modal__texto">{pregunta.texto}</div>}
        <div className="acciones acciones--fin">
          <Boton onClick={() => cerrar(false)}>Cancelar</Boton>
          <Boton variante={pregunta?.peligro ? "peligro" : "primario"} onClick={() => cerrar(true)} autoFocus>
            {pregunta?.si ?? "Confirmar"}
          </Boton>
        </div>
      </Modal>
    </ConfirmarCtx.Provider>
  );
}

export const useConfirmar = () => useContext(ConfirmarCtx);

/** Ejecuta una acción y, si la API pide forzar (hay resultados que se perderían), pregunta y reintenta. */
export function useConForzar() {
  const confirmar = useConfirmar();
  return async <T,>(hacer: (forzar: boolean) => Promise<T>, que = "Esta acción"): Promise<T | undefined> => {
    try {
      return await hacer(false);
    } catch (e) {
      if (e instanceof ErrorApi && e.requiereForzar) {
        const si = await confirmar({
          titulo: "Se perderán resultados",
          texto: (
            <p>
              {e.message} {que} no se puede deshacer, aunque antes se guarda un respaldo automático.
            </p>
          ),
          si: "Continuar igual",
          peligro: true,
        });
        if (si) return hacer(true);
        return undefined;
      }
      throw e;
    }
  };
}

// ── piezas ─────────────────────────────────────────────────────────────────
type BotonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: "primario" | "peligro" | "fantasma" | "normal";
  cargando?: boolean;
  chico?: boolean;
};

export function Boton({ variante = "normal", cargando, chico, className = "", children, disabled, ...resto }: BotonProps) {
  return (
    <button
      type="button"
      className={`b b--${variante}${chico ? " b--chico" : ""} ${className}`}
      disabled={disabled || cargando}
      {...resto}
    >
      {cargando && <span className="giro" aria-hidden="true" />}
      {children}
    </button>
  );
}

export function Campo({ etiqueta, ayuda, children, ancho }: { etiqueta: string; ayuda?: ReactNode; children: ReactNode; ancho?: boolean }) {
  return (
    <label className={`campo${ancho ? " campo--ancho" : ""}`}>
      <span className="campo__etq">{etiqueta}</span>
      {children}
      {ayuda && <span className="campo__ayuda">{ayuda}</span>}
    </label>
  );
}

export const Entrada = (p: InputHTMLAttributes<HTMLInputElement>) => <input className="entrada" {...p} />;
export const Area = (p: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea className="entrada" rows={3} {...p} />;
export const Selector = ({ children, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => (
  <select className="entrada" {...p}>
    {children}
  </select>
);

export function Interruptor({ valor, onCambio, etiqueta }: { valor: boolean; onCambio: (v: boolean) => void; etiqueta: string }) {
  return (
    <label className="interruptor">
      <input type="checkbox" checked={valor} onChange={(e) => onCambio(e.target.checked)} />
      <span className="interruptor__pista" aria-hidden="true" />
      <span>{etiqueta}</span>
    </label>
  );
}

export function Modal({
  abierto,
  titulo,
  onCerrar,
  children,
  chico,
  grande,
}: {
  abierto: boolean;
  titulo: string;
  onCerrar: () => void;
  children: ReactNode;
  chico?: boolean;
  grande?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (abierto && !d.open) d.showModal();
    if (!abierto && d.open) d.close();
  }, [abierto]);
  return (
    <dialog
      ref={ref}
      className={`modal${chico ? " modal--chico" : ""}${grande ? " modal--grande" : ""}`}
      onCancel={(e) => {
        e.preventDefault();
        onCerrar();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onCerrar();
      }}
    >
      {abierto && (
        <div className="modal__panel">
          <header className="modal__cab">
            <h2>{titulo}</h2>
            <button type="button" className="modal__x" onClick={onCerrar} aria-label="Cerrar">
              ×
            </button>
          </header>
          <div className="modal__cuerpo">{children}</div>
        </div>
      )}
    </dialog>
  );
}

export function Pestanas<T extends string>({
  valor,
  onCambio,
  opciones,
}: {
  valor: T;
  onCambio: (v: T) => void;
  opciones: [T, string, number?][];
}) {
  return (
    <div className="pestanas" role="tablist">
      {opciones.map(([id, texto, n]) => (
        <button key={id} type="button" role="tab" aria-selected={valor === id} onClick={() => onCambio(id)}>
          {texto}
          {n ? <span className="pestanas__n">{n}</span> : null}
        </button>
      ))}
    </div>
  );
}

export const Cargando = ({ texto = "Cargando…" }: { texto?: string }) => (
  <div className="cargando">
    <span className="giro" aria-hidden="true" /> {texto}
  </div>
);

export const Vacio = ({ children }: { children: ReactNode }) => <div className="vacio-a">{children}</div>;

export function Insignia({ children, tipo = "normal" }: { children: ReactNode; tipo?: string }) {
  return <span className={`ins ins--${tipo}`}>{children}</span>;
}

export function Avatar({ nombre, tono, url, tam = 32 }: { nombre: string; tono: number; url?: string | null; tam?: number }) {
  const ini = nombre
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0])
    .join("")
    .toUpperCase()
    .slice(0, 2);
  return (
    <span className="av" style={{ width: tam, height: tam, ["--h" as string]: tono, fontSize: tam * 0.38 }}>
      {url ? <img src={url} alt="" /> : ini}
    </span>
  );
}

export function copiar(texto: string): Promise<void> {
  if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(texto);
  const area = document.createElement("textarea");
  area.value = texto;
  document.body.append(area);
  area.select();
  document.execCommand("copy");
  area.remove();
  return Promise.resolve();
}
