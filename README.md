# Torneo Budokai Tenkaichi 3

Sitio de torneos de *Dragon Ball Z: Budokai Tenkaichi 3* entre amigos, con panel de administración. El sitio público muestra el torneo en curso (cuenta regresiva, inscritos, grupos, llaves, combates en vivo y formato), el historial de torneos, el salón de la fama y el perfil de cada jugador. Todo se gestiona desde el panel: no hay archivos que editar ni que desplegar.

## Arquitectura

```
bt3.alejoide.com ──► proxy inverso ──► web    (Astro SSR, BT3_SIN_PANEL=1) ─┐
NetBird ─────────────────────────────► panel  (misma imagen, con /admin)  ──┼─► api (FastAPI) ──► /data
                                                                            │     bt3.db (SQLite, WAL)
                                                                            │     media/ (WebP)
                                                                            └     respaldos/
```

| Pieza | Qué hace |
| --- | --- |
| `apps/api` | FastAPI + SQLAlchemy + Alembic. Motor de formatos, autenticación, imágenes, respaldos. Es la única dueña de la base. |
| `apps/api/app/motor` | Motor del torneo en Python puro (sin base de datos): genera estructuras y calcula tablas, cruces y campeón. |
| `apps/web` | Astro con renderizado en servidor. Sitio público en `.astro` y panel en React (`src/admin`, isla `client:only`). Hace de proxy hacia la API (`/api/*`, `/media/*`). |
| `compose.yaml` | Tres servicios: `api` (sin puertos publicados), `web` (público) y `panel` (solo NetBird). |

Los tipos de TypeScript del frontend se generan del OpenAPI de FastAPI (`pnpm tipos`), así que el frontend no puede desincronizarse de la API sin que falle la compilación.

## Formatos

Un torneo es una secuencia de etapas; los clasificados de una pasan a la siguiente.

| Etapa | Opciones |
| --- | --- |
| **Fase de grupos** | Cantidad de grupos, cuántos pasan por grupo, sorteo por bombos, aleatorio o manual (arrastrando), ida y vuelta, puntos, desempates |
| **Liga** | Todos contra todos, ida y vuelta opcional |
| **Eliminación directa** | Cualquier cantidad de jugadores (pases directos para las mejores semillas), al mejor de N por ronda, semifinal y final propias, tercer puesto, siembra por semilla, cruce de grupos (1.º A vs 2.º B) o sorteo |
| **Doble eliminación** | Cuadro de ganadores y de perdedores, gran final con reinicio opcional |
| **Sistema suizo** | Rondas emparejadas por puntos sin revanchas, pase directo al peor ubicado, Buchholz |

Plantillas al crear: *Grupos + llaves*, *Eliminación directa*, *Doble eliminación*, *Liga* y *Suizo + llaves*.

Desempates disponibles: puntos, diferencia de juegos, juegos a favor, victorias, enfrentamiento directo y Buchholz.

Detalles que cuida el motor:

- Cada lado de un partido guarda de dónde sale (inscripción, semilla, posición de grupo, ganador o perdedor de otro partido). Los cruces se resuelven solos al cargar resultados.
- Si se corrige un resultado y cambia quién jugaba un cruce posterior, ese resultado queda marcado como **«Revisar»** en lugar de mentir.
- Si un jugador se retira, sus partidos pendientes pasan a W.O.
- Mientras una etapa no termina, la siguiente se muestra como provisional.

## Panel de administración

- **Torneos:** asistente de creación (datos, formato, jugadores), duplicar, exportar e importar JSON, borrar, estados (borrador, inscripciones, en curso, finalizado), torneo actual de la portada y vista previa privada de borradores.
- **Formato:** etapas configurables, generación y regeneración (avisa si se pierden resultados y guarda un respaldo), grupos arrastrando jugadores, rondas suizas.
- **Inscritos:** desde el catálogo, nuevos o pegando una lista («Apodo, Personaje»), semillas arrastrando o sorteadas, personaje por torneo, retiros.
- **Partidos:** carga de resultados con un toque (pensada para el móvil), W.O., fecha, nota pública, «en vivo», programación en bloque, deshacer.
- **Datos y textos:** título, kicker, subtítulo, fecha, zona horaria, lugar, cupos, enlace de inscripción, portada con recorte, anuncio destacado, títulos e introducciones de cada sección, secciones visibles y reglas.
- **Invitaciones:** una invitación personal por persona (`/i/<código>`), que se responde una sola vez. Se crean de a una o pegando una lista de nombres, y el panel muestra quién está pendiente, quién confirmó (con su apodo y personaje) y quién rechazó (con su motivo). Al pegar el enlace en WhatsApp, Telegram, Discord, etc. se ve una tarjeta con el logo, el fondo del torneo, «Invitación personal para …», «Estás invitado a un nuevo torneo», el nombre, la fecha, el lugar y «Organizado por …». La imagen (1200×630, menos de 280 KB) se genera al crear la invitación.
- **Compartir:** mensajes listos para WhatsApp (próximos combates, resultados, tablas), enlace público y calendario `.ics` para suscribirse.
- **Jugadores:** catálogo global con foto (recorte), color del aura, bio, datos privados, archivar y fusionar duplicados.
- **Personajes:** catálogo con arte propio y alias (para reconocer «Frieza» como Freezer).
- **Ajustes:** usuario y contraseña, doble factor (TOTP), sesiones abiertas, datos del sitio, respaldos y registro de actividad.

## Invitaciones

Cada invitación es **para una persona** (el panel pide para quién es) y tiene su propio enlace. Es de **un solo uso**: se responde una vez, confirmando o rechazando.

- **Confirmar** inscribe a la persona en el momento, con el apodo y el personaje que elija (opcional). Se puede confirmar mientras haya cupos y el torneo no haya sorteado su primera etapa (o terminado). Si ya no se puede, la página lo explica y solo deja rechazar.
- **Rechazar** deja un motivo opcional que ve el organizador.
- Después de responder, el enlace solo muestra el resultado. Si alguien rechazó por error, el organizador la **reabre** desde el panel (también cuando alguien confirmó y luego fue quitado del torneo).
- Se puede **revocar** (deja de funcionar y se borra la imagen), poner un **vencimiento**, **regenerar la imagen** si cambió el torneo, y cambiar el organizador o el nombre mientras esté pendiente.

### Cómo llegar y agendar

- En *Datos y textos › Ubicación en el mapa* se marca el lugar (tocando el mapa, buscando la dirección o pegando coordenadas). La invitación muestra **¿Cómo llegar?** con un mapa interactivo (Leaflet y OpenStreetMap) y **Abrir en Google Maps**. El sitio público no muestra la ubicación.
- **Agregar a Google Calendar** abre el evento ya completado (dura 4 horas, porque el torneo no tiene hora de fin). Aparece si el torneo tiene una fecha futura.

### Cómo se garantiza «uno por persona»

- **Una invitación vigente por persona y torneo.** No se puede invitar dos veces al mismo nombre (sin distinguir mayúsculas), ni a alguien ya inscrito, ni a un mismo jugador del catálogo.
- **Si el nombre coincide con un jugador del catálogo**, la invitación queda vinculada a él: al confirmar se inscribe ese jugador, con su historial, y su apodo no se puede cambiar. Nunca se duplica.
- **Persona nueva:** al confirmar elige su apodo. Si ya lo usa otro jugador del catálogo, se rechaza y debe elegir otro: nadie puede quedarse con el perfil de otro escribiendo su nombre.
- **El primer clic gana.** El paso de «pendiente» a «respondida» es una sola actualización condicional en la base de datos, y la inscripción ocurre en la misma transacción: si falla algo, la invitación sigue pendiente. Varias confirmaciones simultáneas o un doble clic inscriben una sola vez (hay una prueba que lanza 8 a la vez).
- Los lugares no se reservan por invitación enviada: se dan por orden de confirmación. El panel avisa si hay más pendientes que lugares libres.

### Detalles técnicos

- Las metaetiquetas Open Graph (`og:image` de 1200×630, `og:title`, `og:description`) apuntan a la imagen generada, con dirección absoluta a partir de `BT3_URL_PUBLICA`. Si no está definida, se usa la dirección con la que se pidió la página.
- La imagen usa la portada del torneo como fondo y, si no tiene, el arte por defecto. Se genera con los datos del momento; «Regenerar imagen» crea un archivo nuevo para esquivar cachés. Las apps de mensajería guardan la previsualización por enlace un tiempo.
- La página pública no muestra inscritos ni cuadro, y sirve también para torneos en borrador.
- El código tiene 64 bits aleatorios. La API frena a quien prueba códigos al azar (15 intentos fallidos por IP y espera creciente). Detrás de un proxy, el contenedor `web` usa la IP real que añade el proxy (`BT3_PROXY_CONFIABLE=1`, ya puesto en `compose.yaml`).
- Revocada o vencida: 410. Código inexistente: 404.

## Descargar el juego

`/descargar` explica cómo instalar BT3Rebuild (sin el juego: cada uno usa la imagen de su propio disco). El enlace de descarga y el del Discord de los creadores del port se cargan en *Ajustes › Datos del sitio*.

## Seguridad

- **El panel solo responde por NetBird.** El contenedor público (`web`) arranca con `BT3_SIN_PANEL=1` y devuelve 404 en `/admin` y `/api/admin` aunque se falsee la cabecera `Host`. El contenedor `panel` se publica solo en la IP de NetBird, y tanto Astro como FastAPI comprueban que el host esté en `BT3_HOSTS_ADMIN`.
- **Credenciales aleatorias.** En el primer arranque se crea un usuario y una contraseña de 24 caracteres aleatorios. Se muestran **una sola vez** en el log de la API. Solo se guarda el hash (argon2).
- **Sesión:** token opaco en una cookie `HttpOnly` y `SameSite=Strict` (`Secure` con HTTPS), guardado como hash, con caducidad deslizante (7 días por defecto, máximo 30).
- **CSRF:** las escrituras exigen el token de la sesión en `X-CSRF-Token` y un `Origin` coincidente.
- **Límite de intentos:** 5 fallos en 15 minutos bloquean por IP y por usuario, con espera creciente.
- **Imágenes:** se validan y se recodifican a WebP. Eso descarta metadatos (EXIF, GPS) y cualquier contenido ajeno. No se aceptan SVG.
- **Auditoría** de cada cambio, con deshacer para los resultados.

## Desarrollo

Requisitos: Node 24, pnpm, Python 3.14 y [uv](https://docs.astral.sh/uv/).

```bash
pnpm install
cd apps/api && uv sync

# API con el torneo de ejemplo (puerto 8000, solo local)
cd apps/api && BT3_SEMBRAR_EJEMPLO=1 uv run uvicorn app.main:app --reload --reload-dir app

# Sitio y panel (http://localhost:4321 y http://localhost:4321/admin)
pnpm dev:web
```

En el primer arranque, la API imprime el usuario y la contraseña del panel. Sin `BT3_HOSTS_ADMIN`, el panel responde en cualquier host (solo para desarrollo).

| Comando | Qué hace |
| --- | --- |
| `cd apps/api && uv run pytest` | Pruebas del motor (incluidas pruebas basadas en propiedades) y de la API |
| `cd apps/api && uv run ruff check app tests` | Lint de Python |
| `pnpm tipos` | Regenera `apps/web/src/lib/api.d.ts` desde el OpenAPI |
| `pnpm build:web` | Valida tipos y compila el sitio |
| `cd apps/api && uv run alembic revision --autogenerate -m "…"` | Nueva migración tras cambiar `app/modelos.py` |

La documentación interactiva de la API está en `/api/docs` cuando corre localmente.

## Despliegue con Komodo

Woodpecker (`.woodpecker/`) crea la versión con semantic-release en cada push a `main` y, con el tag, publica `ghcr.io/4l3j0ok/bt3-tournament-maker-web` y `bt3-tournament-maker-api`. Komodo actualiza el stack con las imágenes nuevas.

1. Crea un *Stack* en Komodo apuntando a este repositorio, con *Run Directory* `deploy/`.
2. Carga las variables (ver `.env.ejemplo`):

   | Variable | Ejemplo | Para qué |
   | --- | --- | --- |
   | `BT3_HOSTS_ADMIN` | `servidor.netbird.internal:4322` | Host y puerto con que entras al panel. Obligatoria |
   | `BT3_ADMIN` | `100.x.y.z:4322` | Dónde se publica el panel: **la IP de NetBird del servidor**, nunca `0.0.0.0` |
   | `BT3_URL_PUBLICA` | `https://bt3.alejoide.com` | Enlaces en mensajes y calendario |
   | `BT3_SEMBRAR_EJEMPLO` | `0` | `1` importa el torneo de ejemplo si la base está vacía |

3. Despliega y busca en el log de `api` el bloque **«ACCESO AL PANEL»** con el usuario y la contraseña. Cámbiala desde *Ajustes › Cuenta* si quieres.
4. En el proxy inverso, apunta `bt3.alejoide.com` a `bt3-tournament-maker-web:4321` (red `nginx-proxy`), y `bt3-admin.prodesk.internal` a `bt3-tournament-maker-panel:4321` (agregalo a `BT3_HOSTS_ADMIN`). Como refuerzo, también puedes devolver 404 en `/admin*` y `/api/admin*` desde el proxy.

Los datos viven en el volumen `datos` (`/data`): `bt3.db`, `media/` y `respaldos/`. La API hace un respaldo diario (conserva 14) y otro antes de cualquier operación que borre resultados. Las migraciones de la base se aplican solas al arrancar.

### Mantenimiento desde la terminal del contenedor `api`

```bash
python -m app.cli restablecer-clave        # contraseña nueva y desactiva el doble factor
python -m app.cli crear-admin              # otro administrador con credenciales aleatorias
python -m app.cli importar-yaml archivo.yaml   # importa un torneo en el formato YAML anterior
python -m app.cli respaldo
```

## Migrar desde la versión con YAML

El formato YAML anterior se importa tal cual, con jugadores, personajes, grupos, resultados y llaves:

```bash
python -m app.cli importar-yaml /ruta/a/torneo.yaml
```

`apps/api/app/semillas/ejemplo.yaml` es el archivo que usaba el sitio antes. La prueba `tests/test_oro.py` verifica que el motor nuevo calcula exactamente las mismas tablas, semillas, cruces y fichas que el motor de TypeScript anterior.

## Imágenes

- **Personajes:** los 16 del catálogo inicial (`apps/api/app/semillas/personajes/`) se cargan solos en el primer arranque. Desde el panel se agregan más: lo ideal es un PNG con fondo transparente, figura entera y vertical.
- **Fotos de jugadores:** desde el panel, con recorte cuadrado. Se puede ocultar la foto de alguien en el sitio sin borrarla.
- **Portada:** por torneo, desde *Datos y textos*. Sin portada propia se usa el arte por defecto (`apps/web/src/assets/img/hero.jpg`).

### Cómo elegir imágenes de buena calidad

Ni la resolución declarada ni el peso del archivo bastan: un fotograma de vídeo de 720p ampliado a 4K pesa 6 MB y mide 3840×2160, pero tiene unos 600 px de detalle real. Antes de usar una imagen, pásala por el analizador:

```bash
pip install pillow numpy
python scripts/analizar-imagenes.py imagen1.png imagen2.jpg
```

Muestra formato, píxeles, peso, bits por píxel, **resolución efectiva**, nitidez y artefactos de compresión.

- Para la portada, busca una resolución efectiva de 2300 px o más.
- Descarta fotogramas de tráiler: rondan los 400–900 px efectivos aunque midan 4K.
- Las mejores fuentes son los archivos de diseño de las webs oficiales y los banners de Steam (`library_hero_2x.jpg`).
- En la Dragon Ball Wiki, añade `&format=original` a la URL: sin eso, la CDN entrega un WebP con pérdida aunque el archivo se llame `.png`.
- Budokai Tenkaichi 3 es de PS2/Wii (480p): no existen imágenes HD reales del juego, solo ampliaciones.

## Créditos de las imágenes

Las tipografías Barlow y Barlow Condensed (imagen de las invitaciones) son de Jeremy Tribby, con licencia SIL OFL (`apps/api/app/semillas/fuentes/`).

Los renders de personajes son de *Dragon Ball: Sparking! Zero* (el sucesor de Budokai Tenkaichi), descargados de [Dragon Ball Wiki](https://dragonball.fandom.com) en su versión original sin pérdida. La portada y el fondo de las llaves son arte oficial de *Sparking! Zero* de la web de Bandai Namco. Dragon Ball pertenece a Bird Studio, Shueisha y Toei Animation; el juego, a Bandai Namco. Es un sitio de fans, sin fines de lucro, para un torneo entre amigos.
