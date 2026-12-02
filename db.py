"""
db.py - Acceso a la base de datos SQLite del monitor.

La base se crea sola la primera vez en data/monitor.db usando database/schema.sql.

Uso desde la terminal:
    python db.py --crear                       crea la base (si no existe)
    python db.py --importar resultados         importa los CSV de una carpeta
    python db.py --resumen                     muestra los promedios por sistema y escenario
    python db.py --sesiones                    lista las sesiones guardadas

Proyecto: Monitor web de recursos para máquinas virtuales
Sistemas Operativos I - FICCT UAGRM
"""

import argparse
import csv
import glob
import os
import sqlite3

CARPETA = os.path.dirname(os.path.abspath(__file__))
RUTA_BD = os.environ.get("MONITOR_BD", os.path.join(CARPETA, "data", "monitor.db"))
RUTA_ESQUEMA = os.path.join(CARPETA, "database", "schema.sql")

CAMPOS_MEDICION = ["marca_tiempo", "cpu_pct", "ram_usada_mb", "ram_pct", "swap_usada_mb",
                   "disco_lectura_mbs", "disco_escritura_mbs", "red_bajada_kbs",
                   "red_subida_kbs", "procesos", "temperatura_c",
                   "proceso_cpu_pct", "proceso_ram_mb"]
# Campos que, si faltan, se guardan como 0 (los demás quedan en NULL)
CERO_SI_FALTA = {"swap_usada_mb", "disco_lectura_mbs", "disco_escritura_mbs",
                 "red_bajada_kbs", "red_subida_kbs"}


def conectar(ruta=None):
    """Abre la base (y la crea si no existe). Cada hilo debe usar su propia conexión."""
    ruta = ruta or RUTA_BD
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    con = sqlite3.connect(ruta, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")      # permite leer mientras otro hilo escribe
    with open(RUTA_ESQUEMA, encoding="utf-8") as f:
        con.executescript(f.read())
    return con


# ---------------------------------------------------------------- escritura
def obtener_equipo(con, nombre, so, nucleos, ram_total_mb):
    """Devuelve el id del equipo; lo registra si es nuevo."""
    con.execute("INSERT OR IGNORE INTO equipos (nombre, so, nucleos, ram_total_mb) VALUES (?, ?, ?, ?)",
                (nombre, so, nucleos, ram_total_mb))
    fila = con.execute("SELECT id FROM equipos WHERE nombre = ? AND so = ?", (nombre, so)).fetchone()
    con.commit()
    return fila["id"]


def crear_sesion(con, equipo_id, escenario, repeticion=1, lugar="invitado",
                 mv="", proceso="", origen="registrar", notas="", inicio=None):
    cur = con.execute(
        "INSERT INTO sesiones (equipo_id, escenario, repeticion, lugar, mv, proceso, origen, notas, inicio) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now', 'localtime')))",
        (equipo_id, escenario, repeticion, lugar, mv, proceso, origen, notas, inicio))
    con.commit()
    return cur.lastrowid


def guardar_medicion(con, sesion_id, muestra, confirmar=True):
    valores = []
    for c in CAMPOS_MEDICION:
        v = muestra.get(c)
        if v == "":                       # los campos vacíos de un CSV llegan como ""
            v = None
        if v is None and c in CERO_SI_FALTA:
            v = 0
        valores.append(v)
    con.execute(
        f"INSERT INTO mediciones (sesion_id, {', '.join(CAMPOS_MEDICION)}) "
        f"VALUES (?, {', '.join('?' * len(CAMPOS_MEDICION))})",
        [sesion_id] + valores)
    if confirmar:
        con.commit()


def cerrar_sesion(con, sesion_id, fin=None):
    con.execute("UPDATE sesiones SET fin = COALESCE(?, datetime('now', 'localtime')) WHERE id = ?",
                (fin, sesion_id))
    con.commit()


def borrar_sesion(con, sesion_id):
    con.execute("DELETE FROM sesiones WHERE id = ?", (sesion_id,))
    con.commit()


# ---------------------------------------------------------------- lectura
def listar_sesiones(con):
    return [dict(f) for f in con.execute("SELECT * FROM v_sesiones ORDER BY id DESC")]


def obtener_sesion(con, sesion_id):
    fila = con.execute("SELECT * FROM v_sesiones WHERE id = ?", (sesion_id,)).fetchone()
    return dict(fila) if fila else None


def mediciones_de_sesion(con, sesion_id):
    return [dict(f) for f in con.execute(
        "SELECT * FROM mediciones WHERE sesion_id = ? ORDER BY id", (sesion_id,))]


def resumen(con):
    return [dict(f) for f in con.execute("SELECT * FROM v_resumen")]


# ---------------------------------------------------------------- importación
def importar_csv(con, ruta_csv):
    """Importa un CSV generado por registrar.py como una sesión nueva. Devuelve (sesion_id, filas).
    Si ese archivo ya se importó antes, no lo duplica y devuelve (sesion_existente, 0)."""
    previa = con.execute("SELECT id FROM sesiones WHERE origen IN ('csv', 'registrar') AND notas = ?",
                         (os.path.basename(ruta_csv),)).fetchone()
    if previa:
        return previa["id"], 0
    with open(ruta_csv, encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    if not filas:
        return None, 0
    p = filas[0]
    equipo_id = obtener_equipo(con, p.get("equipo", "desconocido"), p.get("so", "desconocido"), 0, 0)
    sesion_id = crear_sesion(con, equipo_id, p.get("escenario", "?"), int(p.get("repeticion") or 1),
                             p.get("lugar") or "invitado", "", p.get("proceso", ""), "csv",
                             notas=os.path.basename(ruta_csv), inicio=p.get("marca_tiempo"))
    for fila in filas:
        guardar_medicion(con, sesion_id, fila, confirmar=False)
    cerrar_sesion(con, sesion_id, filas[-1].get("marca_tiempo"))
    return sesion_id, len(filas)


# ---------------------------------------------------------------- terminal
def _imprimir(filas, columnas):
    if not filas:
        print("(sin datos)")
        return
    anchos = [max(len(c), *(len(str(f.get(c, ""))) for f in filas)) for c in columnas]
    print("  ".join(c.ljust(a) for c, a in zip(columnas, anchos)))
    print("  ".join("-" * a for a in anchos))
    for f in filas:
        print("  ".join(str("" if f.get(c) is None else f.get(c)).ljust(a) for c, a in zip(columnas, anchos)))


def main():
    parser = argparse.ArgumentParser(description="Base de datos del monitor")
    parser.add_argument("--crear", action="store_true", help="crea la base de datos")
    parser.add_argument("--importar", metavar="CARPETA", help="importa todos los CSV de la carpeta")
    parser.add_argument("--resumen", action="store_true", help="promedios por sistema y escenario")
    parser.add_argument("--sesiones", action="store_true", help="lista las sesiones guardadas")
    args = parser.parse_args()

    con = conectar()
    if args.crear:
        print(f"Base de datos lista en {RUTA_BD}")
    if args.importar:
        for ruta in sorted(glob.glob(os.path.join(args.importar, "*.csv"))):
            sesion, n = importar_csv(con, ruta)
            print(f"  {os.path.basename(ruta)} -> sesión {sesion} ({n} mediciones)")
    if args.sesiones:
        _imprimir(listar_sesiones(con), ["id", "equipo", "so", "lugar", "escenario", "repeticion",
                                         "muestras", "cpu_prom", "ram_prom_mb", "inicio"])
    if args.resumen:
        _imprimir(resumen(con), ["so", "lugar", "mv", "escenario", "repeticiones", "cpu_prom",
                                 "ram_prom_mb", "procesos_prom", "proceso_cpu_prom"])
    if not any(vars(args).values()):
        parser.print_help()
    con.close()


if __name__ == "__main__":
    main()
