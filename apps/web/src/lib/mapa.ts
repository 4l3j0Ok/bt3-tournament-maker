import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./mapa.css";

export type Punto = [latitud: number, longitud: number];

export const pin = L.divIcon({ className: "mapa-pin", iconSize: [26, 26], iconAnchor: [13, 31] });

export function crearMapa(elemento: HTMLElement, centro: Punto, zoom: number): L.Map {
  // Sin zoom con la rueda, para no atrapar el desplazamiento de la página.
  const mapa = L.map(elemento, { scrollWheelZoom: false }).setView(centro, zoom);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).addTo(mapa);
  return mapa;
}
