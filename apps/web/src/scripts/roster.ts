const lista = document.querySelector<HTMLElement>("[data-roster]");

if (lista) {
  const buscar = document.querySelector<HTMLInputElement>("[data-roster-buscar]");
  const chips = document.querySelectorAll<HTMLButtonElement>("[data-roster-filtro]");
  const vacio = document.querySelector<HTMLElement>("[data-roster-vacio]");
  let filtro = "todos";

  const normalizar = (texto: string): string =>
    texto.toLowerCase().normalize("NFD").replace(/\p{Diacritic}/gu, "");

  const aplicar = (): void => {
    const consulta = normalizar(buscar?.value.trim() ?? "");
    let visibles = 0;

    lista.querySelectorAll<HTMLElement>("[data-roster-item]").forEach((item) => {
      const coincide = !consulta || (item.dataset.texto ?? "").includes(consulta);
      const etiquetas = (item.dataset.tags ?? "").split(" ");
      const pasa = filtro === "todos" || etiquetas.includes(filtro);
      item.hidden = !(coincide && pasa);
      if (!item.hidden) visibles++;
    });

    lista.querySelectorAll<HTMLElement>("[data-roster-libre]").forEach((item) => {
      item.hidden = Boolean(consulta) || filtro !== "todos";
    });

    if (vacio) vacio.hidden = visibles > 0;
  };

  buscar?.addEventListener("input", aplicar);
  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      filtro = chip.dataset.rosterFiltro ?? "todos";
      chips.forEach((otro) => otro.setAttribute("aria-pressed", String(otro === chip)));
      aplicar();
    });
  });
}
