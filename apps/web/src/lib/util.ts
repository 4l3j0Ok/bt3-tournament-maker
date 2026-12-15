export function iniciales(nombre: string): string {
  const partes = nombre
    .replace(/[^\p{L}\p{N}\s_-]/gu, "")
    .split(/[\s_-]+/)
    .filter(Boolean);
  const texto = partes.length > 1 ? partes[0][0] + partes[1][0] : nombre.slice(0, 2);
  return texto.toUpperCase();
}

export function formatoFecha(iso: string, zona: string): string {
  const partes = new Intl.DateTimeFormat("es-AR", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: zona,
  }).formatToParts(new Date(iso));
  const valor = (tipo: string): string => partes.find((parte) => parte.type === tipo)?.value ?? "";
  const limpio = (texto: string): string => texto.replace(".", "");
  return `${limpio(valor("weekday"))} ${valor("day")} ${limpio(valor("month"))} · ${valor("hour")}:${valor("minute")}`;
}

export function formatoFechaLarga(iso: string, zona: string): string {
  return new Intl.DateTimeFormat("es-AR", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: zona,
  }).format(new Date(iso));
}

export function formatoHora(iso: string, zona: string): string {
  return new Intl.DateTimeFormat("es-AR", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
    timeZone: zona,
  }).format(new Date(iso));
}
