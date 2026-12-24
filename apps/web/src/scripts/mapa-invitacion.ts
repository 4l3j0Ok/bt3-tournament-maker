import L from "leaflet";
import { crearMapa, pin, type Punto } from "../lib/mapa";

const elemento = document.querySelector<HTMLElement>("[data-mapa]");

if (elemento) {
  const punto: Punto = [Number(elemento.dataset.lat), Number(elemento.dataset.lng)];
  L.marker(punto, { icon: pin, keyboard: false }).addTo(crearMapa(elemento, punto, 16));
}
