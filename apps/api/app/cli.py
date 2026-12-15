"""Comandos de mantenimiento: ``python -m app.cli <comando>``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import select


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Mantenimiento del torneo BT3.")
    sub = parser.add_subparsers(dest="comando", required=True)
    crear = sub.add_parser("crear-admin", help="Crea un administrador con usuario y contraseña aleatorios.")
    crear.add_argument("--usuario")
    reset = sub.add_parser(
        "restablecer-clave", help="Genera una contraseña nueva y desactiva el doble factor."
    )
    reset.add_argument("--usuario", help="Por defecto, el primer administrador.")
    imp = sub.add_parser("importar-yaml", help="Importa un torneo en el formato YAML de la versión anterior.")
    imp.add_argument("ruta", type=Path)
    imp.add_argument("--no-actual", action="store_true", help="No marcarlo como torneo actual.")
    sub.add_parser("respaldo", help="Crea un respaldo de la base.")
    sub.add_parser("openapi", help="Imprime el esquema OpenAPI.")
    args = parser.parse_args(argv)

    if args.comando == "openapi":
        from .main import crear_app

        print(json.dumps(crear_app(iniciar=False).openapi(), ensure_ascii=False, indent=1))
        return 0

    from .db import nueva_sesion
    from .main import migrar
    from .modelos import Admin, Sesion
    from .servicios import respaldos
    from .servicios.sembrar import anunciar_credenciales, crear_admin, importar_yaml, sembrar_personajes

    migrar()
    with nueva_sesion() as db:
        if args.comando == "crear-admin":
            usuario, clave = crear_admin(db, args.usuario)
            db.commit()
            anunciar_credenciales(usuario, clave)
        elif args.comando == "restablecer-clave":
            consulta = select(Admin).order_by(Admin.id)
            if args.usuario:
                consulta = consulta.where(Admin.usuario == args.usuario)
            admin = db.scalar(consulta)
            if admin is None:
                print("No existe ese administrador.", file=sys.stderr)
                return 1
            usuario, clave = crear_admin(db, admin.usuario)
            admin.totp_activo = False
            admin.totp_secreto = None
            db.query(Sesion).filter(Sesion.admin_id == admin.id).delete()
            db.commit()
            anunciar_credenciales(usuario, clave)
        elif args.comando == "importar-yaml":
            sembrar_personajes(db)
            t = importar_yaml(db, args.ruta, actual=not args.no_actual)
            db.commit()
            print(f"Importado «{t.titulo}» (id {t.id}, /torneos/{t.slug}).")
        elif args.comando == "respaldo":
            print(respaldos.crear("manual"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
