const cabecera = document.querySelector<HTMLElement>("[data-top]");

const alDesplazar = (): void => {
  cabecera?.classList.toggle("is-solid", window.scrollY > 40);
};
alDesplazar();
window.addEventListener("scroll", alDesplazar, { passive: true });

const enlaces = new Map<string, HTMLAnchorElement>();
document.querySelectorAll<HTMLAnchorElement>("[data-nav]").forEach((enlace) => {
  enlaces.set(enlace.dataset.nav ?? "", enlace);
});

const observador = new IntersectionObserver(
  (entradas) => {
    for (const entrada of entradas) {
      if (!entrada.isIntersecting) continue;
      enlaces.forEach((enlace) => enlace.removeAttribute("aria-current"));
      enlaces.get(entrada.target.id)?.setAttribute("aria-current", "true");
    }
  },
  { rootMargin: "-45% 0px -50% 0px" },
);

enlaces.forEach((_, id) => {
  const seccion = document.getElementById(id);
  if (seccion) observador.observe(seccion);
});
