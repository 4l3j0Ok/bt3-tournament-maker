import { Selector } from "../ui";

const REGIONES: Record<string, string> = {
  Africa: "África",
  America: "América",
  Antarctica: "Antártida",
  Asia: "Asia",
  Atlantic: "Atlántico",
  Australia: "Australia",
  Europe: "Europa",
  Indian: "Índico",
  Pacific: "Pacífico",
};

// Algunos navegadores todavía devuelven los identificadores viejos.
const NOMBRES_NUEVOS: Record<string, string> = {
  "America/Buenos_Aires": "America/Argentina/Buenos_Aires",
  "America/Catamarca": "America/Argentina/Catamarca",
  "America/Cordoba": "America/Argentina/Cordoba",
  "America/Jujuy": "America/Argentina/Jujuy",
  "America/Mendoza": "America/Argentina/Mendoza",
  "Asia/Calcutta": "Asia/Kolkata",
  "Europe/Kiev": "Europe/Kyiv",
};

export const zonaActual = (zona: string): string => NOMBRES_NUEVOS[zona] ?? zona;

function desfase(zona: string): string {
  return new Intl.DateTimeFormat("en-US", { timeZone: zona, timeZoneName: "shortOffset" })
    .formatToParts(new Date())
    .find((p) => p.type === "timeZoneName")!.value;
}

/** «America/Argentina/Buenos_Aires» → «Buenos Aires, Argentina (GMT-3)». */
function nombre(zona: string): string {
  const partes = zona.split("/");
  const lugar = (partes.length > 1 ? partes.slice(1) : partes).reverse().join(", ").replaceAll("_", " ");
  return `${lugar} (${desfase(zona)})`;
}

function agrupar(zonas: string[]): [string, [string, string][]][] {
  const grupos = new Map<string, [string, string][]>();
  for (const zona of zonas) {
    const region = REGIONES[zona.split("/")[0]] ?? "Otras";
    if (!grupos.has(region)) grupos.set(region, []);
    grupos.get(region)!.push([zona, nombre(zona)]);
  }
  return [...grupos].map(([region, opciones]) => [region, opciones.sort((a, b) => a[1].localeCompare(b[1], "es"))]);
}

const ZONAS = [...new Set(Intl.supportedValuesOf("timeZone").map(zonaActual)), "UTC"];

export function SelectorZona({ valor, onCambio }: { valor: string; onCambio: (zona: string) => void }) {
  // La zona guardada puede no figurar en la lista del navegador: se agrega para no perderla.
  const grupos = agrupar(ZONAS.includes(valor) ? ZONAS : [...ZONAS, valor]);
  return (
    <Selector value={valor} onChange={(e) => onCambio(e.target.value)}>
      {grupos.map(([region, opciones]) => (
        <optgroup key={region} label={region}>
          {opciones.map(([zona, texto]) => (
            <option key={zona} value={zona}>
              {texto}
            </option>
          ))}
        </optgroup>
      ))}
    </Selector>
  );
}
