import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type SyntheticEvent } from "react";
import { BrowserRouter, NavLink, Route, Routes, useNavigate } from "react-router";
import { ErrorApi, get, ponerCsrf, post, type S } from "./api";
import { AvisosProvider, Boton, Campo, Cargando, ConfirmarProvider, Entrada } from "./ui";
import Panel from "./paginas/Panel";
import Torneos from "./paginas/Torneos";
import Torneo from "./paginas/Torneo";
import Jugadores from "./paginas/Jugadores";
import Personajes from "./paginas/Personajes";
import Ajustes from "./paginas/Ajustes";
import "./admin.css";

const cliente = new QueryClient({
  defaultOptions: {
    queries: { retry: (n, e) => !(e instanceof ErrorApi && [401, 403, 404].includes(e.estado)) && n < 2, staleTime: 5_000 },
  },
});

export default function App() {
  return (
    <QueryClientProvider client={cliente}>
      <AvisosProvider>
        <ConfirmarProvider>
          <BrowserRouter basename="/admin">
            <Sesion />
          </BrowserRouter>
        </ConfirmarProvider>
      </AvisosProvider>
    </QueryClientProvider>
  );
}

function Sesion() {
  const qc = useQueryClient();
  const yo = useQuery({
    queryKey: ["yo"],
    queryFn: async () => {
      const datos = await get<S["Yo"]>("/auth/yo");
      ponerCsrf(datos.csrf);
      return datos;
    },
    retry: false,
  });
  useEffect(() => {
    const vencida = () => qc.setQueryData(["yo"], null);
    window.addEventListener("bt3:sesion-vencida", vencida);
    return () => window.removeEventListener("bt3:sesion-vencida", vencida);
  }, [qc]);

  if (yo.isPending) return <Cargando texto="Abriendo el panel…" />;
  if (!yo.data) return <Login />;
  return <Marco usuario={yo.data.usuario} />;
}

function Login() {
  const qc = useQueryClient();
  const [usuario, setUsuario] = useState("");
  const [clave, setClave] = useState("");
  const [codigo, setCodigo] = useState("");
  const [pideCodigo, setPideCodigo] = useState(false);
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  async function entrar(e: SyntheticEvent) {
    e.preventDefault();
    setEnviando(true);
    setError("");
    try {
      const datos = await post<S["Yo"]>("/auth/login", { usuario, clave, codigo: codigo || null });
      ponerCsrf(datos.csrf);
      qc.setQueryData(["yo"], datos);
    } catch (err) {
      if (err instanceof ErrorApi && err.message === "totp_requerido") {
        setPideCodigo(true);
      } else {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setEnviando(false);
    }
  }

  return (
    <main className="login">
      <form className="login__caja" onSubmit={entrar}>
        <p className="login__marca">
          <span>BT3</span> Panel
        </p>
        <h1>Iniciar sesión</h1>
        <Campo etiqueta="Usuario">
          <Entrada value={usuario} onChange={(e) => setUsuario(e.target.value)} autoComplete="username" autoFocus required />
        </Campo>
        <Campo etiqueta="Contraseña">
          <Entrada type="password" value={clave} onChange={(e) => setClave(e.target.value)} autoComplete="current-password" required />
        </Campo>
        {pideCodigo && (
          <Campo etiqueta="Código de verificación" ayuda="El código de 6 dígitos de tu app de autenticación.">
            <Entrada value={codigo} onChange={(e) => setCodigo(e.target.value)} inputMode="numeric" autoComplete="one-time-code" autoFocus required />
          </Campo>
        )}
        {error && <p className="error-a" role="alert">{error}</p>}
        <Boton type="submit" variante="primario" cargando={enviando}>
          Entrar
        </Boton>
        <p className="login__nota">
          ¿Perdiste el acceso? En el servidor: <code>python -m app.cli restablecer-clave</code>
        </p>
      </form>
    </main>
  );
}

function Marco({ usuario }: { usuario: string }) {
  const qc = useQueryClient();
  const navegar = useNavigate();
  const [menu, setMenu] = useState(false);

  async function salir() {
    await post("/auth/logout").catch(() => undefined);
    qc.clear();
    qc.setQueryData(["yo"], null);
    navegar("/");
  }

  const enlaces: [string, string][] = [
    ["/", "Panel"],
    ["/torneos", "Torneos"],
    ["/jugadores", "Jugadores"],
    ["/personajes", "Personajes"],
    ["/ajustes", "Ajustes"],
  ];

  return (
    <div className={`marco${menu ? " marco--menu" : ""}`}>
      <aside className="lateral">
        <div className="lateral__marca">
          <span>BT3</span> Panel
        </div>
        <nav onClick={() => setMenu(false)}>
          {enlaces.map(([a, t]) => (
            <NavLink key={a} to={a} end={a === "/"}>
              {t}
            </NavLink>
          ))}
        </nav>
        <div className="lateral__pie">
          <a href="/" target="_blank" rel="noopener">
            Ver sitio público ↗
          </a>
          <span className="lateral__usuario">{usuario}</span>
          <Boton chico variante="fantasma" onClick={salir}>
            Cerrar sesión
          </Boton>
        </div>
      </aside>
      <button type="button" className="menu-btn" onClick={() => setMenu((m) => !m)} aria-label="Menú">
        ☰
      </button>
      <main className="contenido">
        <Routes>
          <Route path="/" element={<Panel />} />
          <Route path="/torneos" element={<Torneos />} />
          <Route path="/torneos/:id/*" element={<Torneo />} />
          <Route path="/jugadores" element={<Jugadores />} />
          <Route path="/personajes" element={<Personajes />} />
          <Route path="/ajustes" element={<Ajustes />} />
          <Route path="*" element={<p>Página no encontrada.</p>} />
        </Routes>
      </main>
    </div>
  );
}
