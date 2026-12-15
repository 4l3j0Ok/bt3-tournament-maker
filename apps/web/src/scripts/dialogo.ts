const dialogo = document.querySelector<HTMLDialogElement>("#dialogo");
const cuerpo = dialogo?.querySelector<HTMLElement>("[data-dialogo-cuerpo]");
let origen: HTMLElement | null = null;

function abrirJugador(id: string): void {
  const plantilla = document.querySelector<HTMLTemplateElement>(
    `template[data-player-detail="${CSS.escape(id)}"]`,
  );
  if (!plantilla || !dialogo || !cuerpo) return;
  cuerpo.replaceChildren(plantilla.content.cloneNode(true));
  origen = document.activeElement as HTMLElement | null;
  if (!dialogo.open) dialogo.showModal();
  dialogo.scrollTo({ top: 0 });
}

document.addEventListener("click", (evento) => {
  const objetivo = evento.target as Element;

  const jugador = objetivo.closest<HTMLElement>("[data-open-player]")?.dataset.openPlayer;
  if (jugador) {
    evento.preventDefault();
    abrirJugador(jugador);
    return;
  }

  const seguir = objetivo.closest<HTMLElement>("[data-trace]")?.dataset.trace;
  if (seguir && dialogo) {
    dialogo.close();
    document.dispatchEvent(new CustomEvent("torneo:seguir", { detail: { id: seguir } }));
    return;
  }

  if (dialogo && (objetivo.closest("[data-cerrar]") || objetivo === dialogo)) dialogo.close();
});

dialogo?.addEventListener("close", () => {
  cuerpo?.replaceChildren();
  origen?.focus({ preventScroll: true });
});
