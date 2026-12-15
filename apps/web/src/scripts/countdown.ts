const filas = document.querySelectorAll<HTMLElement>("[data-countdown]");

const pad = (n: number): string => String(n).padStart(2, "0");

function actualizar(): void {
  for (const fila of filas) {
    const objetivo = Date.parse(fila.dataset.countdown ?? "");
    if (Number.isNaN(objetivo)) continue;

    const dif = Math.max(0, objetivo - Date.now());
    const valores: Record<string, number> = {
      d: Math.floor(dif / 864e5),
      h: Math.floor((dif % 864e5) / 36e5),
      m: Math.floor((dif % 36e5) / 6e4),
      s: Math.floor((dif % 6e4) / 1e3),
    };
    fila.querySelectorAll<HTMLElement>("[data-unidad]").forEach((el) => {
      el.textContent = pad(valores[el.dataset.unidad ?? ""] ?? 0);
    });

    if (dif === 0 && !fila.classList.contains("is-done")) {
      fila.classList.add("is-done");
      const clave = `cuenta-${fila.dataset.countdown}`;
      if (!sessionStorage.getItem(clave)) {
        sessionStorage.setItem(clave, "1");
        setTimeout(() => location.reload(), 2500);
      }
    }
  }
}

if (filas.length > 0) {
  actualizar();
  setInterval(actualizar, 1000);
}
