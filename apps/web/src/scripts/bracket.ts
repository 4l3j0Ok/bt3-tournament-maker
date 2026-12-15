const raices = document.querySelectorAll<HTMLElement>("[data-bracket]");
const areas = document.querySelectorAll<HTMLElement>("[data-bracket-scroll]");

if (raices.length > 0) {
  const pin = document.querySelector<HTMLElement>("[data-pin]");
  const pinNombre = document.querySelector<HTMLElement>("[data-pin-nombre]");
  let fijado: string | null = null;

  const marcar = (id: string | null): void => {
    raices.forEach((raiz) => {
      raiz.classList.toggle("is-tracing", Boolean(id));
      raiz.querySelectorAll(".trace, .match--trace").forEach((el) => el.classList.remove("trace", "match--trace"));
      if (!id) return;
      raiz.querySelectorAll<HTMLElement>(`[data-player="${CSS.escape(id)}"]`).forEach((el) => {
        el.classList.add("trace");
        el.closest(".match")?.classList.add("match--trace");
      });
    });
  };

  const jugadorDe = (objetivo: EventTarget | null): string | null =>
    (objetivo as Element | null)?.closest<HTMLElement>("[data-player]")?.dataset.player ?? null;

  raices.forEach((raiz) => {
    raiz.addEventListener("pointerover", (evento) => {
      if (!fijado) marcar(jugadorDe(evento.target));
    });
    raiz.addEventListener("pointerleave", () => {
      if (!fijado) marcar(null);
    });
    raiz.addEventListener("focusin", (evento) => {
      if (!fijado) marcar(jugadorDe(evento.target));
    });
    raiz.addEventListener("focusout", () => {
      if (!fijado) marcar(null);
    });
  });

  document.querySelectorAll<HTMLElement>("[data-ir-ronda]").forEach((boton) => {
    boton.addEventListener("click", () => {
      const columna = document.querySelector<HTMLElement>(`[data-ronda="${CSS.escape(boton.dataset.irRonda ?? "")}"]`);
      const area = columna?.closest<HTMLElement>("[data-bracket-scroll]");
      if (!columna || !area) return;
      area.scrollIntoView({ behavior: "smooth", block: "nearest" });
      const caja = columna.getBoundingClientRect();
      const marco = area.getBoundingClientRect();
      area.scrollTo({ left: area.scrollLeft + (caja.left - marco.left) - 20, behavior: "smooth" });
    });
  });

  document.addEventListener("torneo:seguir", (evento) => {
    const id = (evento as CustomEvent<{ id: string }>).detail.id;
    fijado = id;
    marcar(id);
    const apariciones = document.querySelectorAll<HTMLElement>(`[data-bracket] [data-player="${CSS.escape(id)}"]`);
    const nombre = apariciones[0]?.querySelector<HTMLElement>(".lado__nombre")?.textContent ?? id;
    if (pinNombre) pinNombre.textContent = nombre;
    if (pin) pin.hidden = false;
    apariciones[apariciones.length - 1]?.scrollIntoView({ behavior: "smooth", block: "center", inline: "center" });
  });

  document.querySelector("[data-pin-quitar]")?.addEventListener("click", () => {
    fijado = null;
    marcar(null);
    if (pin) pin.hidden = true;
  });
}

areas.forEach((area) => {
  let arrastre: { x: number; izquierda: number; movido: boolean } | null = null;
  let suprimir = false;

  area.addEventListener("pointerdown", (evento) => {
    if (evento.pointerType !== "mouse" || evento.button !== 0) return;
    arrastre = { x: evento.clientX, izquierda: area.scrollLeft, movido: false };
  });
  window.addEventListener("pointermove", (evento) => {
    if (!arrastre) return;
    const dx = evento.clientX - arrastre.x;
    if (Math.abs(dx) > 5) {
      arrastre.movido = true;
      area.classList.add("is-arrastrando");
    }
    if (arrastre.movido) area.scrollLeft = arrastre.izquierda - dx;
  });
  window.addEventListener("pointerup", () => {
    if (arrastre?.movido) {
      suprimir = true;
      setTimeout(() => (suprimir = false), 0);
    }
    arrastre = null;
    area.classList.remove("is-arrastrando");
  });
  area.addEventListener(
    "click",
    (evento) => {
      if (suprimir) {
        evento.stopPropagation();
        evento.preventDefault();
      }
    },
    true,
  );
});
