const raiz = document.querySelector<HTMLElement>("[data-invitacion]");

if (raiz) {
  const token = raiz.dataset.invitacion ?? "";
  const acciones = raiz.querySelector<HTMLElement>("[data-acciones]");
  const formularios = new Map<string, HTMLFormElement>();
  raiz.querySelectorAll<HTMLFormElement>("[data-form]").forEach((f) => formularios.set(f.dataset.form ?? "", f));

  const mostrar = (cual: string | null): void => {
    if (acciones) acciones.hidden = cual !== null;
    formularios.forEach((f, nombre) => {
      f.hidden = nombre !== cual;
    });
    if (cual) formularios.get(cual)?.querySelector<HTMLElement>("input:not([type=radio]), textarea, button[type=submit]")?.focus();
  };

  raiz.querySelectorAll<HTMLElement>("[data-abrir]").forEach((b) => b.addEventListener("click", () => mostrar(b.dataset.abrir ?? null)));
  raiz.querySelectorAll<HTMLElement>("[data-volver]").forEach((b) => b.addEventListener("click", () => mostrar(null)));

  const mensajeDe = (cuerpo: unknown): string => {
    const detalle = (cuerpo as { detail?: unknown } | null)?.detail;
    if (typeof detalle === "string") return detalle;
    if (Array.isArray(detalle)) return detalle.map((d: { msg?: string }) => d.msg ?? "").join(" · ");
    return "No se pudo guardar tu respuesta. Intenta de nuevo.";
  };

  formularios.forEach((formulario, cual) => {
    const error = formulario.querySelector<HTMLElement>("[data-error]");
    const enviar = formulario.querySelector<HTMLButtonElement>("button[type=submit]");
    let enCurso = false;

    formulario.addEventListener("submit", async (evento) => {
      evento.preventDefault();
      if (enCurso) return; // un doble clic no manda dos respuestas
      enCurso = true;
      if (enviar) enviar.disabled = true;
      if (error) error.hidden = true;

      const datos = new FormData(formulario);
      let cuerpo: FormData | string;
      let cabeceras: Record<string, string>;
      if (cual === "aceptar") {
        // Con foto hay que mandar multipart: el navegador pone el límite (boundary) solo.
        const envio = new FormData();
        const apodo = String(datos.get("apodo") ?? "").trim();
        const personaje = String(datos.get("personaje") ?? "");
        const bio = String(datos.get("bio") ?? "").trim();
        const foto = datos.get("foto");
        if (apodo) envio.set("apodo", apodo);
        if (personaje) envio.set("personaje_id", personaje);
        if (bio) envio.set("bio", bio);
        if (foto instanceof File && foto.size > 0) envio.set("foto", foto);
        cuerpo = envio;
        cabeceras = { accept: "application/json" };
      } else {
        cuerpo = JSON.stringify({ motivo: String(datos.get("motivo") ?? "").trim() || null });
        cabeceras = { "content-type": "application/json", accept: "application/json" };
      }

      try {
        const respuesta = await fetch(`/api/public/invitaciones/${encodeURIComponent(token)}/${cual}`, {
          method: "POST",
          headers: cabeceras,
          body: cuerpo,
        });
        if (respuesta.ok) {
          location.reload();
          return;
        }
        const texto = mensajeDe(await respuesta.json().catch(() => null));
        if (error) {
          error.textContent = texto;
          error.hidden = false;
        }
        // Si la invitación ya se usó en otra pestaña, se muestra el resultado real.
        if (respuesta.status === 409 && /ya fue usada/i.test(texto)) setTimeout(() => location.reload(), 2200);
        if (respuesta.status === 410) setTimeout(() => location.reload(), 1500);
      } catch {
        if (error) {
          error.textContent = "Sin conexión. Revisa tu internet e intenta de nuevo.";
          error.hidden = false;
        }
      }
      enCurso = false;
      if (enviar) enviar.disabled = false;
    });
  });
}
