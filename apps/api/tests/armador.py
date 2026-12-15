"""Arma torneos en memoria para probar el motor sin base de datos."""

from __future__ import annotations

from datetime import UTC, datetime
from itertools import count

from app.motor import EntradaEtapa, EntradaGrupo, EntradaJugador, EntradaPartido, EntradaTorneo, calcular
from app.motor.estructura import construir, ronda_suizo
from app.motor.formatos import validar_config
from app.motor.salida import Calculo


class Armador:
    def __init__(self, nombres: list[str], estado: str = "en_curso"):
        self.jugadores = [EntradaJugador(i + 1, n, semilla=i + 1) for i, n in enumerate(nombres)]
        self.etapas: list[EntradaEtapa] = []
        self.estado = estado
        self._ids = count(1)

    def id_de(self, nombre: str) -> int:
        return next(j.id for j in self.jugadores if j.nombre == nombre)

    def torneo(self) -> EntradaTorneo:
        return EntradaTorneo(self.estado, None, self.jugadores, self.etapas, cupos=len(self.jugadores))

    def calcular(self, ahora: datetime | None = None) -> Calculo:
        return calcular(self.torneo(), ahora or datetime(2026, 12, 10, 15, tzinfo=UTC))

    def etapa(self, tipo: str, config: dict | None = None, semilla: int | None = 7) -> EntradaEtapa:
        cfg = validar_config(tipo, config)
        previo = self.etapas[-1] if self.etapas else None
        etapa = EntradaEtapa(len(self.etapas) + 1, len(self.etapas) + 1, tipo, tipo, cfg, generada=True)
        if previo is None:
            inscritos = [j.id for j in sorted(self.jugadores, key=lambda j: (j.semilla or 0, j.id))]
            cantidad = len(inscritos)
        else:
            inscritos = []
            calc = self.calcular()
            cantidad = calc.etapas[-1].avanzan
        estructura = construir(
            tipo,
            cfg,
            primera=previo is None,
            inscritos=inscritos,
            cantidad=cantidad,
            previo=previo,
            semilla=semilla,
        )
        for i, (nombre, miembros) in enumerate(estructura.grupos):
            etapa.grupos.append(EntradaGrupo(1000 * etapa.id + i, nombre, i, miembros))
        for p in estructura.partidos:
            etapa.partidos.append(self._partido(etapa, p))
        self.etapas.append(etapa)
        return etapa

    def _partido(self, etapa: EntradaEtapa, p) -> EntradaPartido:
        return EntradaPartido(
            id=next(self._ids),
            clave=p.clave,
            llave=p.llave,
            ronda=p.ronda,
            orden=p.orden,
            fuente_a=p.fuente_a,
            fuente_b=p.fuente_b,
            mejor_de=p.mejor_de,
            grupo_id=None if p.grupo is None else 1000 * etapa.id + p.grupo,
            condicion=p.condicion,
        )

    def ronda_suizo(self, etapa: EntradaEtapa) -> None:
        calc = self.calcular()
        salida = next(e for e in calc.etapas if e.id == etapa.id)
        for p in ronda_suizo(etapa, salida, {j.id for j in self.jugadores if j.retirado}):
            etapa.partidos.append(self._partido(etapa, p))

    def cargar(self, etapa: EntradaEtapa, clave: str, pa: int, pb: int, registrar: bool = True) -> None:
        p = next(x for x in etapa.partidos if x.clave == clave)
        p.puntos_a, p.puntos_b = pa, pb
        if registrar:
            calc = self.calcular()
            salida = next(x for x in calc.partidos if x.id == p.id)
            p.reg_a, p.reg_b = salida.a.jugador, salida.b.jugador

    def jugar_todo(self, etapa: EntradaEtapa, ganador=None) -> Calculo:
        """Carga resultados de todos los partidos listos (gana la mejor semilla salvo ``ganador``)."""
        while True:
            calc = self.calcular()
            listos = [p for p in calc.partidos if p.etapa_id == etapa.id and p.estado == "listo"]
            if not listos:
                return calc
            for p in listos:
                gana_a = ganador(p) if ganador else (p.a.jugador or 0) < (p.b.jugador or 0)
                n = (p.mejor_de + 1) // 2
                self.cargar(etapa, p.clave, n if gana_a else 0, 0 if gana_a else n, registrar=False)
                e = next(x for x in etapa.partidos if x.id == p.id)
                e.reg_a, e.reg_b = p.a.jugador, p.b.jugador
