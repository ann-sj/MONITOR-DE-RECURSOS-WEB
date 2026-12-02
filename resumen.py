"""
resumen.py - Calcula los promedios por sistema y escenario a partir de la
base de datos (vista v_resumen) y los guarda en resumen.csv para abrirlos en
Excel o LibreOffice Calc.

Uso:
    python resumen.py                      usa lo que ya está en data/monitor.db
    python resumen.py --importar resultados  primero importa los CSV de esa carpeta
                                             (por ejemplo, los traídos desde otra MV)
"""

import argparse
import csv

import db

COLUMNAS = ["so", "lugar", "mv", "escenario", "repeticiones", "muestras", "cpu_prom",
            "ram_prom_mb", "lectura_prom_mbs", "escritura_prom_mbs", "procesos_prom",
            "proceso_cpu_prom", "proceso_ram_prom_mb"]


def main():
    parser = argparse.ArgumentParser(description="Resumen de la investigación")
    parser.add_argument("--importar", metavar="CARPETA", help="importa antes los CSV de la carpeta")
    args = parser.parse_args()

    con = db.conectar()
    if args.importar:
        import glob
        import os
        for ruta in sorted(glob.glob(os.path.join(args.importar, "*.csv"))):
            sesion, n = db.importar_csv(con, ruta)
            print(f"Importado {os.path.basename(ruta)} -> sesión {sesion} ({n} mediciones)")

    filas = db.resumen(con)
    con.close()
    if not filas:
        print("La base de datos está vacía. Graba una sesión desde el dashboard o con registrar.py")
        return

    with open("resumen.csv", "w", newline="", encoding="utf-8") as salida:
        escritor = csv.DictWriter(salida, fieldnames=COLUMNAS, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)

    f = lambda v, d=1: "—" if v is None else f"{v:.{d}f}"
    print(f"{'Sistema':30} {'Lugar':9} {'MV':10} {'Esc':4} {'Rep':>3} {'CPU %':>7} {'RAM MB':>8} "
          f"{'Proc':>5} {'MV CPU%':>8}")
    for r in filas:
        print(f"{r['so'][:30]:30} {r['lugar']:9} {r['mv'][:10]:10} {r['escenario']:4} {r['repeticiones']:>3} "
              f"{f(r['cpu_prom'], 2):>7} {f(r['ram_prom_mb'], 0):>8} {f(r['procesos_prom'], 0):>5} "
              f"{f(r['proceso_cpu_prom'], 2):>8}")
    print("\nGuardado en resumen.csv")


if __name__ == "__main__":
    main()
