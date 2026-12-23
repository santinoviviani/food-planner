"""Abre la app web: python -m food_planner.web  (después entrá a http://localhost:8000)"""
import argparse

from .servidor import App, crear_servidor


def main():
    parser = argparse.ArgumentParser(description="Food Planner: app web de la versión 1")
    parser.add_argument("--puerto", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1",
                        help="Usá 0.0.0.0 para abrirla desde el celular en la misma red wifi.")
    args = parser.parse_args()
    app = App(asistente="config")
    try:
        servidor = crear_servidor(app, args.host, args.puerto)
    except OSError:
        raise SystemExit(f"No se pudo abrir en el puerto {args.puerto}: seguramente ya hay otra copia de la app abierta.\n"
                         "Buscá la otra terminal, cerrala con Ctrl+C y volvé a probar.") from None
    print("IA: activa, " + app.asistente.nombre if app.asistente else "IA: apagada (" + (app.error_ia or "sin clave en config_local.json") + ")")
    print(f"Food Planner andando en http://localhost:{args.puerto}  (Ctrl+C para cerrar)")
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nListo, cerrado.")
    finally:
        servidor.server_close()


if __name__ == "__main__":
    main()
