"""Cálculo del estado completo de un torneo a partir de su estructura y sus resultados."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime

from .generar import LETRAS, NOMBRE_POR_CANTIDAD, TITULO_POR_CANTIDAD, rondas_suizo
from .salida import Calculo, Etapa, Ficha, Fila, Grupo, Lado, Objetivo, Partido, Ronda
from .tipos import EntradaEtapa, EntradaPartido, EntradaTorneo, Fuente

DECIDIDOS = ("jugado", "wo")
CERRADOS = ("jugado", "wo", "bye", "no_necesario")
LEJANO = datetime.max.replace(tzinfo=UTC)


@dataclass
class Valor:
    jugador: int | None = None
    bye: bool = False
    provisional: bool = False
    origen: str | None = None

    @property
    def definido(self) -> bool:
        return self.jugador is not None or self.bye


@dataclass
class Res:
    a: Valor
    b: Valor
    estado: str
    ganador: Valor | None = None
    perdedor: Valor | None = None
    gana_a: bool | None = None
    puntos: tuple[int, int] | None = None
    aviso: str | None = None


@dataclass
class Ctx:
    etapa: EntradaEtapa
    entrantes: list[int | None]
    provisional: bool
    hay_datos: bool
    previo: Ctx | None
    por_clave: dict[str, EntradaPartido] = field(default_factory=dict)
    res: dict[str, Res] = field(default_factory=dict)
    nombres: dict[str, tuple[str, str]] = field(default_factory=dict)
    filas_grupo: list[list[Fila]] = field(default_factory=list)
    nombres_grupo: list[str] = field(default_factory=list)
    grupo_de_id: dict[int, int] = field(default_factory=dict)
    salida: Etapa | None = None
    completa: bool = False
    alguno_jugado: bool = False
    clasificacion: list[int] = field(default_factory=list)
    eliminados: dict[int, str] = field(default_factory=dict)

    @property
    def semilla_de(self) -> dict[int, int]:
        return {j: i + 1 for i, j in enumerate(self.entrantes) if j is not None}


def _necesarios(mejor_de: int) -> int:
    return (mejor_de + 1) // 2


def _fecha_orden(fecha: datetime | None, vacio: datetime) -> datetime:
    if fecha is None:
        return vacio
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)


class Calculadora:
    def __init__(self, torneo: EntradaTorneo, ahora: datetime):
        self.t = torneo
        self.ahora = ahora if ahora.tzinfo else ahora.replace(tzinfo=UTC)
        self.jug = {j.id: j for j in torneo.jugadores}
        self.partidos: list[Partido] = []
        self.ctxs: list[Ctx] = []

    # ── nombres ────────────────────────────────────────────────────────────
    def _nombres(self, ctx: Ctx) -> None:
        e = ctx.etapa
        por_ronda: dict[tuple[str, int], int] = defaultdict(int)
        for p in e.partidos:
            por_ronda[(p.llave, p.ronda)] += 1
        ultima_l = max((r for (ll, r) in por_ronda if ll == "L"), default=0)
        grupo_nombre = {g.id: g.nombre for g in e.grupos}
        for p in e.partidos:
            m = por_ronda[(p.llave, p.ronda)]
            if p.llave == "W":
                base = NOMBRE_POR_CANTIDAD.get(m, f"Ronda {p.ronda}")
                corto = TITULO_POR_CANTIDAD.get(m, f"Ronda {p.ronda} ·")
                titulo = corto if m == 1 else f"{corto} {p.orden}"
                if e.tipo == "doble":
                    base = "Final de ganadores" if m == 1 else f"Ganadores · {base}"
                    titulo = "Final de ganadores" if m == 1 else f"Ganadores · {titulo}"
                ctx.nombres[p.clave] = (base, titulo)
            elif p.llave == "L":
                if p.ronda == ultima_l:
                    ctx.nombres[p.clave] = ("Final de perdedores", "Final de perdedores")
                else:
                    titulo = f"Perdedores R{p.ronda}" + (f" · {p.orden}" if m > 1 else "")
                    ctx.nombres[p.clave] = (f"Perdedores · Ronda {p.ronda}", titulo)
            elif p.llave == "F":
                nombre = "Gran final" if p.ronda == 1 else "Gran final · reinicio"
                ctx.nombres[p.clave] = (nombre, nombre)
            elif p.llave == "3P":
                ctx.nombres[p.clave] = ("Tercer puesto", "Tercer puesto")
            elif p.llave == "S":
                ctx.nombres[p.clave] = (f"Ronda {p.ronda}", f"Ronda {p.ronda} · Mesa {p.orden}")
            else:
                if e.tipo == "liga":
                    ctx.nombres[p.clave] = (f"Jornada {p.ronda}", f"Jornada {p.ronda}")
                else:
                    g = grupo_nombre.get(p.grupo_id or -1, "?")
                    ctx.nombres[p.clave] = (f"Jornada {p.ronda}", f"Grupo {g}")

    # ── fuentes ────────────────────────────────────────────────────────────
    def _valor(self, ctx: Ctx, fuente: Fuente) -> Valor:
        if fuente.get("bye"):
            return Valor(bye=True)
        if "i" in fuente:
            return Valor(jugador=int(fuente["i"]))
        if "s" in fuente:
            n = int(fuente["s"])
            origen = f"Semilla {n}"
            if n > len(ctx.entrantes):
                return Valor(bye=True, origen=origen)
            jugador = ctx.entrantes[n - 1]
            return Valor(jugador=jugador, provisional=ctx.provisional, origen=origen)
        if "gp" in fuente:
            indice, pos = (int(x) for x in fuente["gp"])
            prev = ctx.previo
            nombre = LETRAS[indice] if indice < len(LETRAS) else str(indice + 1)
            if prev and indice < len(prev.nombres_grupo):
                nombre = prev.nombres_grupo[indice]
            origen = f"{pos}.º Grupo {nombre}"
            if ctx.etapa.config.get("semillas_manuales"):
                return Valor(origen=origen)
            if not prev or not prev.alguno_jugado or indice >= len(prev.filas_grupo):
                return Valor(provisional=True, origen=origen)
            filas = prev.filas_grupo[indice]
            jugador = filas[pos - 1].jugador if pos <= len(filas) else None
            return Valor(jugador=jugador, provisional=not prev.completa, origen=origen)
        clave = fuente.get("g") or fuente.get("p")
        if clave:
            titulo = ctx.nombres.get(clave, (clave, clave))[1]
            es_ganador = "g" in fuente
            origen = f"{'Ganador' if es_ganador else 'Perdedor'} {titulo}"
            res = self._resolver(ctx, clave)
            v = res.ganador if es_ganador else res.perdedor
            if v is None:
                return Valor(origen=origen, provisional=res.a.provisional or res.b.provisional)
            return Valor(jugador=v.jugador, bye=v.bye, provisional=v.provisional, origen=origen)
        return Valor()

    def _resolver(self, ctx: Ctx, clave: str) -> Res:
        if clave in ctx.res:
            return ctx.res[clave]
        p = ctx.por_clave[clave]
        a = self._valor(ctx, p.fuente_a)
        b = self._valor(ctx, p.fuente_b)
        res = self._resultado(ctx, p, a, b)
        ctx.res[clave] = res
        return res

    def _resultado(self, ctx: Ctx, p: EntradaPartido, a: Valor, b: Valor) -> Res:
        if p.condicion and "gana_b" in p.condicion:
            previo = self._resolver(ctx, p.condicion["gana_b"])
            if previo.estado in DECIDIDOS and previo.gana_a is True:
                return Res(a, b, "no_necesario")
            if previo.estado not in DECIDIDOS:
                return Res(a, b, "pendiente")
        if a.bye and b.bye:
            return Res(a, b, "bye", ganador=Valor(bye=True), perdedor=Valor(bye=True))
        if a.bye or b.bye:
            otro = b if a.bye else a
            if otro.jugador is None:
                return Res(a, b, "pendiente")
            return Res(a, b, "bye", ganador=otro, perdedor=Valor(bye=True), gana_a=not a.bye)
        if a.jugador is None or b.jugador is None:
            return Res(a, b, "pendiente")

        provisional = a.provisional or b.provisional
        if p.tiene_resultado:
            if p.reg_a is not None and (p.reg_a, p.reg_b) != (a.jugador, b.jugador):
                return Res(
                    a,
                    b,
                    "invalido",
                    aviso="El resultado guardado era de otro cruce. Revisa y vuelve a cargarlo.",
                )
            if p.wo in ("a", "b"):
                gana_a = p.wo == "a"
                n = _necesarios(p.mejor_de)
                puntos = (n, 0) if gana_a else (0, n)
                estado = "wo"
            else:
                pa, pb = p.puntos_a or 0, p.puntos_b or 0
                gana_a = pa > pb
                puntos = (pa, pb)
                estado = "jugado"
            return Res(
                a,
                b,
                estado,
                ganador=a if gana_a else b,
                perdedor=b if gana_a else a,
                gana_a=gana_a,
                puntos=puntos,
            )
        ra = self.jug.get(a.jugador)
        rb = self.jug.get(b.jugador)
        ret_a = bool(ra and ra.retirado)
        ret_b = bool(rb and rb.retirado)
        if (ret_a or ret_b) and not provisional:
            if ret_a and ret_b:
                return Res(a, b, "wo", ganador=Valor(bye=True), perdedor=Valor(bye=True))
            gana_a = ret_b
            n = _necesarios(p.mejor_de)
            return Res(
                a,
                b,
                "wo",
                ganador=a if gana_a else b,
                perdedor=b if gana_a else a,
                gana_a=gana_a,
                puntos=(n, 0) if gana_a else (0, n),
                aviso="Retiro",
            )
        if provisional:
            return Res(a, b, "pendiente", aviso="Depende de una etapa que todavía no terminó.")
        return Res(a, b, "listo")

    # ── tablas ─────────────────────────────────────────────────────────────
    def _tabla(
        self, miembros: list[int], partidos: list[tuple[EntradaPartido, Res]], cfg: dict
    ) -> list[Fila]:
        filas = {j: Fila(jugador=j, pos=0) for j in miembros}
        rivales: dict[int, list[int]] = defaultdict(list)
        enfrent: list[tuple[int, int, int, int]] = []
        orden = sorted(partidos, key=lambda x: (_fecha_orden(x[0].fecha, LEJANO), x[0].ronda, x[0].orden))
        pv, pd = cfg.get("puntos_victoria", 3), cfg.get("puntos_derrota", 0)
        for _p, r in orden:
            if r.estado == "bye" and r.ganador and r.ganador.jugador in filas:
                f = filas[r.ganador.jugador]
                f.pj += 1
                f.g += 1
                f.pts += cfg.get("puntos_bye", pv)
                f.forma.append("G")
                continue
            if r.estado not in DECIDIDOS or r.puntos is None:
                continue
            ja, jb = r.a.jugador, r.b.jugador
            if ja not in filas or jb not in filas:
                continue
            fa, fb = filas[ja], filas[jb]
            pa, pb = r.puntos
            for f, a_favor, en_contra, gano in ((fa, pa, pb, r.gana_a), (fb, pb, pa, not r.gana_a)):
                f.pj += 1
                f.jf += a_favor
                f.jc += en_contra
                if gano:
                    f.g += 1
                    f.pts += pv
                    f.forma.append("G")
                else:
                    f.p += 1
                    f.pts += pd
                    f.forma.append("P")
            rivales[ja].append(jb)
            rivales[jb].append(ja)
            enfrent.append((ja, jb, pa, pb))
        for f in filas.values():
            f.dif = f.jf - f.jc
            f.forma = f.forma[-5:]
        criterios = list(cfg.get("desempate") or ["pts", "dif", "jf"])
        if "buchholz" in criterios:
            for f in filas.values():
                f.buchholz = sum(filas[r].pts for r in rivales[f.jugador] if r in filas)
        lista = self._ordenar(list(filas.values()), criterios, enfrent, pv)
        for i, f in enumerate(lista):
            f.pos = i + 1
        return lista

    def _ordenar(
        self, filas: list[Fila], criterios: list[str], enfrent: list[tuple[int, int, int, int]], pv: int
    ) -> list[Fila]:
        if len(filas) <= 1:
            return filas
        if not criterios:
            return sorted(filas, key=lambda f: self._nombre(f.jugador).casefold())
        criterio, resto = criterios[0], criterios[1:]
        if criterio == "h2h":
            bloque = {f.jugador for f in filas}
            mini: dict[int, int] = defaultdict(int)
            for ja, jb, pa, pb in enfrent:
                if ja in bloque and jb in bloque:
                    mini[ja if pa > pb else jb] += pv
            valor = {f.jugador: mini[f.jugador] for f in filas}
        else:
            valor = {f.jugador: getattr(f, criterio) or 0 for f in filas}
        grupos: dict[int, list[Fila]] = defaultdict(list)
        for f in filas:
            grupos[valor[f.jugador]].append(f)
        salida: list[Fila] = []
        for v in sorted(grupos, reverse=True):
            salida.extend(self._ordenar(grupos[v], resto, enfrent, pv))
        return salida

    def _nombre(self, jugador: int | None) -> str:
        j = self.jug.get(jugador or -1)
        return j.nombre if j else ""

    # ── etapas ─────────────────────────────────────────────────────────────
    def _entrantes(self, etapa: EntradaEtapa, previo: Ctx | None) -> tuple[list[int | None], bool, bool]:
        manual = [j for j in etapa.config.get("semillas_manuales") or [] if j in self.jug]
        if manual:
            return list(manual), False, True
        if previo is None:
            orden = sorted(
                self.t.jugadores,
                key=lambda j: (j.semilla is None, j.semilla or 0, j.nombre.casefold(), j.id),
            )
            return [j.id for j in orden], False, True
        avance = previo.clasificacion
        cantidad = self._cantidad_avance(previo)
        if not previo.alguno_jugado:
            return [None] * cantidad, True, False
        lista: list[int | None] = list(avance[:cantidad])
        lista += [None] * (cantidad - len(lista))
        return lista, not previo.completa, True

    def _cantidad_avance(self, ctx: Ctx) -> int:
        cfg = ctx.etapa.config
        n = cfg.get("avanzan") or 0
        if ctx.etapa.tipo == "grupos":
            tamanos = [len(g.miembros) for g in ctx.etapa.grupos] or [0]
            if not ctx.etapa.grupos:
                total = len(ctx.entrantes)
                return total if not n else min(total, n * (cfg.get("grupos") or 1))
            return sum(min(t, n) if n else t for t in tamanos)
        total = len(ctx.entrantes)
        return min(total, n) if n else total

    def _etapa(self, etapa: EntradaEtapa, previo: Ctx | None) -> Ctx:
        entrantes, provisional, hay_datos = self._entrantes(etapa, previo)
        ctx = Ctx(etapa, entrantes, provisional, hay_datos, previo)
        ctx.por_clave = {p.clave: p for p in etapa.partidos}
        ctx.grupo_de_id = {g.id: i for i, g in enumerate(sorted(etapa.grupos, key=lambda g: g.orden))}
        self._nombres(ctx)
        for p in etapa.partidos:
            self._resolver(ctx, p.clave)

        cfg = etapa.config
        semillas = ctx.semilla_de
        salida_partidos: dict[str, Partido] = {}
        for p in etapa.partidos:
            r = ctx.res[p.clave]
            ronda_nombre, titulo = ctx.nombres[p.clave]
            lados = []
            for valor, fuente, es_a in ((r.a, p.fuente_a, True), (r.b, p.fuente_b, False)):
                semilla = int(fuente["s"]) if "s" in fuente else semillas.get(valor.jugador or -1)
                puntaje = None
                gano = None
                if r.estado in DECIDIDOS and r.puntos:
                    puntaje = r.puntos[0] if es_a else r.puntos[1]
                if r.gana_a is not None and r.estado in (*DECIDIDOS, "bye"):
                    gano = r.gana_a if es_a else not r.gana_a
                lados.append(
                    Lado(
                        jugador=valor.jugador,
                        bye=valor.bye,
                        origen=valor.origen,
                        semilla=semilla if etapa.tipo in ("eliminacion", "doble") else None,
                        puntaje=puntaje,
                        gano=gano,
                        provisional=valor.provisional,
                    )
                )
            grupo = None
            if p.grupo_id is not None and etapa.tipo == "grupos":
                grupo = next((g.nombre for g in etapa.grupos if g.id == p.grupo_id), None)
            salida_partidos[p.clave] = Partido(
                id=p.id,
                clave=p.clave,
                etapa_id=etapa.id,
                etapa=etapa.nombre,
                llave=p.llave,
                ronda=p.ronda,
                ronda_nombre=ronda_nombre,
                titulo=titulo,
                grupo=grupo,
                a=lados[0],
                b=lados[1],
                mejor_de=p.mejor_de,
                fecha=p.fecha,
                estado=r.estado,  # type: ignore[arg-type]
                en_vivo=p.en_vivo and r.estado == "listo",
                ganador=r.ganador.jugador if r.ganador and r.estado in (*DECIDIDOS, "bye") else None,
                perdedor=r.perdedor.jugador if r.perdedor and r.estado in DECIDIDOS else None,
                notas=p.notas,
                aviso=r.aviso,
            )
        self.partidos.extend(salida_partidos.values())

        estados = [ctx.res[p.clave].estado for p in etapa.partidos]
        ctx.alguno_jugado = any(s in DECIDIDOS for s in estados)
        total_rondas = None
        generadas = None
        if etapa.tipo == "suizo":
            total_rondas = rondas_suizo(len([j for j in entrantes if j is not None]) or len(entrantes), cfg)
            generadas = max((p.ronda for p in etapa.partidos), default=0)
        ctx.completa = (
            etapa.generada
            and bool(etapa.partidos)
            and all(s in CERRADOS for s in estados)
            and (total_rondas is None or (generadas or 0) >= total_rondas)
        )

        out = Etapa(
            id=etapa.id,
            orden=etapa.orden,
            tipo=etapa.tipo,
            nombre=etapa.nombre,
            estado="completa" if ctx.completa else "en_curso" if ctx.alguno_jugado else "pendiente",
            generada=etapa.generada,
            config=cfg,
            entrantes=entrantes,
            entrada_provisional=provisional,
            rondas_totales=total_rondas,
            rondas_generadas=generadas,
            jugados=sum(1 for s in estados if s in DECIDIDOS),
            total=sum(1 for s in estados if s not in ("bye", "no_necesario")),
        )
        if etapa.tipo == "suizo" and total_rondas and generadas is not None and generadas < total_rondas:
            out.total += (total_rondas - generadas) * (len(entrantes) // 2)

        if etapa.tipo in ("grupos", "liga"):
            self._todos_contra_todos(ctx, out, salida_partidos)
        elif etapa.tipo == "suizo":
            self._suizo(ctx, out, salida_partidos)
        else:
            self._llaves(ctx, out, salida_partidos)

        out.clasificacion = ctx.clasificacion
        out.avanzan = self._cantidad_avance(ctx)
        if provisional and previo is not None and etapa.generada:
            out.aviso = (
                f"Se completa cuando termine «{previo.etapa.nombre}». Hasta entonces, el cuadro es provisional."
                if hay_datos
                else f"Se arma al terminar «{previo.etapa.nombre}»."
            )
        ctx.salida = out
        return ctx

    def _rondas(self, ctx: Ctx, out: Etapa, partidos: dict[str, Partido], llaves: tuple[str, ...]) -> None:
        orden_llave = {ll: i for i, ll in enumerate(llaves)}
        grupos: dict[tuple[str, int], list[EntradaPartido]] = defaultdict(list)
        for p in ctx.etapa.partidos:
            if p.llave in orden_llave:
                grupos[(p.llave, p.ronda)].append(p)
        for llave, ronda in sorted(grupos, key=lambda k: (orden_llave[k[0]], k[1])):
            lista = sorted(grupos[(llave, ronda)], key=lambda p: p.orden)
            out.rondas.append(
                Ronda(
                    id=f"{llave}{ronda}",
                    llave=llave,
                    numero=ronda,
                    nombre=ctx.nombres[lista[0].clave][0],
                    mejor_de=lista[0].mejor_de,
                    partidos=[partidos[p.clave].id for p in lista],
                )
            )

    def _todos_contra_todos(self, ctx: Ctx, out: Etapa, partidos: dict[str, Partido]) -> None:
        cfg = ctx.etapa.config
        avanzan = cfg.get("avanzan") or 0
        grupos = sorted(ctx.etapa.grupos, key=lambda g: g.orden)
        for _indice, g in enumerate(grupos):
            miembros: list[int] = []
            for fuente in g.miembros:
                v = self._valor(ctx, fuente)
                if v.jugador is not None:
                    miembros.append(v.jugador)
            suyos = [(p, ctx.res[p.clave]) for p in ctx.etapa.partidos if p.grupo_id == g.id]
            filas = self._tabla(miembros, suyos, cfg)
            completo = bool(suyos) and all(r.estado in CERRADOS for _, r in suyos)
            for f in filas:
                if ctx.etapa.tipo == "grupos":
                    f.avanza = not avanzan or f.pos <= avanzan
                else:
                    f.avanza = bool(avanzan) and f.pos <= avanzan
            ctx.filas_grupo.append(filas)
            ctx.nombres_grupo.append(g.nombre)
            orden_partidos = sorted(suyos, key=lambda x: (x[0].ronda, x[0].orden))
            out.grupos.append(
                Grupo(
                    id=g.id,
                    nombre=g.nombre,
                    filas=filas,
                    partidos=[partidos[p.clave].id for p, _ in orden_partidos],
                    completo=completo,
                    jugados=sum(1 for _, r in suyos if r.estado in DECIDIDOS),
                )
            )
        if ctx.etapa.tipo == "liga":
            out.tabla = ctx.filas_grupo[0] if ctx.filas_grupo else []
            out.grupos = []
            self._rondas(ctx, out, partidos, ("G",))
            ctx.clasificacion = [f.jugador for f in out.tabla]
            return
        # Clasificación global: todos los primeros, luego los segundos… comparados entre sí.
        criterios = [c for c in (cfg.get("desempate") or ["pts", "dif", "jf"]) if c != "h2h"]
        maximo = max((len(f) for f in ctx.filas_grupo), default=0)
        orden: list[int] = []
        for pos in range(maximo):
            nivel = [f[pos] for f in ctx.filas_grupo if pos < len(f)]
            orden.extend(f.jugador for f in self._ordenar(nivel, criterios, [], 0))
        ctx.clasificacion = orden

    def _suizo(self, ctx: Ctx, out: Etapa, partidos: dict[str, Partido]) -> None:
        cfg = ctx.etapa.config
        miembros = [j for j in ctx.entrantes if j is not None]
        suyos = [(p, ctx.res[p.clave]) for p in ctx.etapa.partidos]
        out.tabla = self._tabla(miembros, suyos, cfg)
        avanzan = cfg.get("avanzan") or 0
        for f in out.tabla:
            f.avanza = bool(avanzan) and f.pos <= avanzan
        self._rondas(ctx, out, partidos, ("S",))
        ctx.clasificacion = [f.jugador for f in out.tabla]
        abiertas = any(r.estado not in CERRADOS for _, r in suyos)
        out.puede_generar_ronda = (
            not abiertas
            and not ctx.provisional
            and None not in ctx.entrantes
            and (out.rondas_generadas or 0) < (out.rondas_totales or 0)
        )

    def _llaves(self, ctx: Ctx, out: Etapa, partidos: dict[str, Partido]) -> None:
        doble = ctx.etapa.tipo == "doble"
        self._rondas(ctx, out, partidos, ("W", "L", "F", "3P") if doble else ("W", "3P"))
        semillas = ctx.semilla_de
        rondas_w = max((p.ronda for p in ctx.etapa.partidos if p.llave == "W"), default=0)
        nivel: dict[int, float] = {}
        derrotas: dict[int, int] = defaultdict(int)

        def subir(jugador: int | None, valor: float) -> None:
            if jugador is not None:
                nivel[jugador] = max(nivel.get(jugador, 0), valor)

        orden_llave = {"W": 0, "L": 1, "3P": 2, "F": 3}
        for p in sorted(ctx.etapa.partidos, key=lambda p: (orden_llave.get(p.llave, 9), p.ronda, p.orden)):
            r = ctx.res[p.clave]
            base = p.ronda if p.llave in ("W", "L") else rondas_w + 0.5
            if doble and p.llave == "W":
                base = p.ronda * 0.01
            if p.llave == "F":
                base = 1000 + p.ronda
            for v in (r.a, r.b):
                subir(v.jugador, base)
            if r.estado not in DECIDIDOS or not r.perdedor or r.perdedor.jugador is None:
                continue
            perdedor = r.perdedor.jugador
            derrotas[perdedor] += 1
            nombre = ctx.nombres[p.clave][0]
            if p.llave == "3P":
                subir(r.ganador.jugador if r.ganador else None, rondas_w - 0.25)
                ctx.eliminados[perdedor] = "Cuarto puesto"
                if r.ganador and r.ganador.jugador is not None:
                    ctx.eliminados[r.ganador.jugador] = "Tercer puesto"
                continue
            if not doble or derrotas[perdedor] >= 2 or p.llave == "L":
                ctx.eliminados.setdefault(perdedor, f"Eliminado · {nombre}")
        # Campeón y subcampeón.
        campeon, sub = self._final(ctx)
        if campeon is not None:
            nivel[campeon] = 10_000
            ctx.eliminados.pop(campeon, None)
        if sub is not None:
            nivel[sub] = 9_999
            ctx.eliminados[sub] = "Subcampeón"
        jugadores = {j for j in nivel if j is not None}
        ctx.clasificacion = sorted(jugadores, key=lambda j: (-nivel[j], semillas.get(j, 999), j))

    def _final(self, ctx: Ctx) -> tuple[int | None, int | None]:
        if ctx.etapa.tipo == "doble":
            f1 = ctx.res.get("F")
            f2 = ctx.res.get("F2")
            if f2 and f2.estado in DECIDIDOS:
                return self._par(f2)
            if f1 and f1.estado in DECIDIDOS and (f1.gana_a or f2 is None):
                return self._par(f1)
            return None, None
        rondas_w = max((p.ronda for p in ctx.etapa.partidos if p.llave == "W"), default=0)
        final = next((p for p in ctx.etapa.partidos if p.llave == "W" and p.ronda == rondas_w), None)
        if not final:
            return None, None
        r = ctx.res[final.clave]
        if r.estado in DECIDIDOS or (r.estado == "bye" and r.ganador):
            return self._par(r)
        return None, None

    @staticmethod
    def _par(r: Res) -> tuple[int | None, int | None]:
        g = r.ganador.jugador if r.ganador else None
        p = r.perdedor.jugador if r.perdedor and not r.perdedor.bye else None
        return g, p

    # ── torneo ─────────────────────────────────────────────────────────────
    def calcular(self) -> Calculo:
        previo: Ctx | None = None
        for etapa in sorted(self.t.etapas, key=lambda e: e.orden):
            ctx = self._etapa(etapa, previo)
            self.ctxs.append(ctx)
            previo = ctx

        ultimo = self.ctxs[-1] if self.ctxs else None
        campeon = sub = tercero = None
        if ultimo and ultimo.completa:
            clas = ultimo.clasificacion
            if ultimo.etapa.tipo in ("eliminacion", "doble"):
                campeon, sub = self._final(ultimo)
                terceros = [j for j, t in ultimo.eliminados.items() if t == "Tercer puesto"]
                if terceros:
                    tercero = terceros[0]
                elif ultimo.etapa.tipo == "doble":
                    restantes = [j for j in clas if j not in (campeon, sub)]
                    tercero = restantes[0] if restantes else None
            else:
                campeon = clas[0] if clas else None
                sub = clas[1] if len(clas) > 1 else None
                tercero = clas[2] if len(clas) > 2 else None

        por_id = {p.id: p for p in self.partidos}
        decididos = [p for p in self.partidos if p.estado in DECIDIDOS]
        listos = [p for p in self.partidos if p.estado == "listo"]
        con_fecha = sorted((p for p in listos if p.fecha), key=lambda p: _fecha_orden(p.fecha, LEJANO))
        recientes = sorted(
            decididos, key=lambda p: _fecha_orden(p.fecha, datetime.min.replace(tzinfo=UTC)), reverse=True
        )
        total = sum(c.salida.total for c in self.ctxs if c.salida)

        fase_texto = self._fase_texto(campeon)
        objetivo = None
        inicio = _fecha_orden(self.t.fecha_inicio, LEJANO) if self.t.fecha_inicio else None
        if inicio and self.ahora < inicio and campeon is None:
            objetivo = Objetivo(fecha=inicio, texto="El torneo comienza en")
        elif campeon is None and self.t.estado == "en_curso":
            futuros = [p for p in con_fecha if _fecha_orden(p.fecha, LEJANO) > self.ahora]
            if futuros:
                sig = futuros[0]
                objetivo = Objetivo(
                    fecha=sig.fecha,  # type: ignore[arg-type]
                    texto=(
                        f"Próximo combate · {self._nombre(sig.a.jugador)} vs {self._nombre(sig.b.jugador)} en"
                    ),
                )

        return Calculo(
            etapas=[c.salida for c in self.ctxs if c.salida],
            partidos=self.partidos,
            campeon=campeon,
            subcampeon=sub,
            tercero=tercero,
            fase_texto=fase_texto,
            jugados=len(decididos),
            total=total,
            proximos=[p.id for p in con_fecha],
            por_programar=[p.id for p in listos if not p.fecha],
            recientes=[p.id for p in recientes],
            en_vivo=[p.id for p in listos if p.en_vivo],
            invalidos=[p.id for p in self.partidos if p.estado == "invalido"],
            objetivo=objetivo,
            fichas=self._fichas(campeon, sub, tercero, por_id),
        )

    def _fase_texto(self, campeon: int | None) -> str:
        if self.t.estado == "borrador":
            return "Borrador"
        if self.t.estado == "finalizado" or campeon is not None:
            return "Torneo finalizado"
        generadas = [c for c in self.ctxs if c.etapa.generada]
        if self.t.estado == "inscripciones" or not generadas:
            return "Cupos completos" if len(self.t.jugadores) >= self.t.cupos else "Inscripciones abiertas"
        activa = next((c for c in generadas if not c.completa), None)
        if activa is None:
            return "Torneo finalizado" if len(generadas) == len(self.ctxs) else self.ctxs[-1].etapa.nombre
        if activa.etapa.tipo in ("grupos", "liga"):
            return activa.etapa.nombre
        abiertas = [
            p
            for p in sorted(
                activa.etapa.partidos, key=lambda p: ({"W": 0, "L": 0, "S": 0}.get(p.llave, 1), p.ronda)
            )
            if activa.res[p.clave].estado not in CERRADOS
        ]
        if not abiertas:
            return activa.etapa.nombre
        return f"{activa.etapa.nombre} · {activa.nombres[abiertas[0].clave][0]}"

    def _fichas(
        self, campeon: int | None, sub: int | None, tercero: int | None, por_id: dict[int, Partido]
    ) -> dict[int, Ficha]:
        fichas: dict[int, Ficha] = {}
        orden_etapa = {c.etapa.id: i for i, c in enumerate(self.ctxs)}
        for j in self.t.jugadores:
            suyos = [p for p in self.partidos if j.id in (p.a.jugador, p.b.jugador)]
            suyos.sort(key=lambda p: (_fecha_orden(p.fecha, LEJANO), orden_etapa[p.etapa_id], p.ronda))
            f = Ficha(jugador=j.id, etapa="inscrito", estado="Inscrito", partidos=[p.id for p in suyos])
            for p in suyos:
                if p.estado not in DECIDIDOS or p.a.puntaje is None:
                    continue
                es_a = p.a.jugador == j.id
                mio, suyo = (p.a.puntaje, p.b.puntaje or 0) if es_a else (p.b.puntaje or 0, p.a.puntaje)
                f.jf += mio
                f.jc += suyo
                if p.ganador == j.id:
                    f.g += 1
                else:
                    f.p += 1
            for c in self.ctxs:
                if c.etapa.tipo == "grupos":
                    for nombre, filas in zip(c.nombres_grupo, c.filas_grupo, strict=False):
                        fila = next((x for x in filas if x.jugador == j.id), None)
                        if fila and f.grupo is None:
                            f.grupo, f.pos_grupo = nombre, fila.pos
                if c.etapa.tipo in ("eliminacion", "doble") and not c.provisional and j.id in c.semilla_de:
                    f.semilla = c.semilla_de[j.id]

            if campeon == j.id:
                f.etapa, f.estado = "campeon", "Campeón"
            elif j.retirado:
                f.etapa, f.estado = "retirado", "Retirado"
            elif sub == j.id:
                f.etapa, f.estado = "eliminado", "Subcampeón"
            elif tercero == j.id:
                f.etapa, f.estado = "eliminado", "Tercer puesto"
            else:
                self._estado_ficha(f, j.id)
            fichas[j.id] = f
        return fichas

    def _estado_ficha(self, f: Ficha, jugador: int) -> None:
        for i, c in enumerate(self.ctxs):
            if jugador in c.eliminados:
                f.etapa, f.estado = "eliminado", c.eliminados[jugador]
                return
            siguiente = self.ctxs[i + 1] if i + 1 < len(self.ctxs) else None
            participa = jugador in c.entrantes or any(
                jugador in (x.jugador for x in filas) for filas in c.filas_grupo
            )
            if not participa:
                continue
            if siguiente and c.completa and jugador not in siguiente.entrantes:
                f.etapa, f.estado = "eliminado", f"Eliminado en {c.etapa.nombre.lower()}"
                return
            if c.etapa.generada and not c.completa:
                detalle = f" · Grupo {f.grupo}" if c.etapa.tipo == "grupos" and f.grupo else ""
                f.etapa, f.estado = "activo", f"{c.etapa.nombre}{detalle}"
                return
        if f.etapa == "inscrito" and any(c.etapa.generada for c in self.ctxs):
            f.etapa, f.estado = "activo", "En competencia"


def calcular(torneo: EntradaTorneo, ahora: datetime | None = None) -> Calculo:
    return Calculadora(torneo, ahora or datetime.now(UTC)).calcular()
