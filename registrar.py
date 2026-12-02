"""
registrar.py - Guarda una muestra por segundo en la base de datos (data/monitor.db)
y en un archivo CSV, para la investigación.

Dentro de la máquina virtual (sistema invitado):
    python registrar.py --escenario E1 --segundos 300 --repeticion 1

En el equipo anfitrión, midiendo además el proceso de VirtualBox:
    python registrar.py --escenario E1 --segundos 300 --repeticion 1 --lugar anfitrion --proceso VirtualBoxVM

Escenarios: E0 Anfitrión sin MV (línea base) · E1 Reposo · E2 Navegador · E3 Ofimática
            E4 Video · E5 Carga intensa

Proyecto: Monitor web de recursos para máquinas virtuales
Sistemas Operativos I - FICCT UAGRM
"""

import argparse
import csv
import os
import time

import psutil

import db
from metricas import MB, Monitor

COLUMNAS = ["marca_tiempo", "equipo", "so", "lugar", "escenario", "repeticion",
            "cpu_pct", "ram_usada_mb", "ram_pct", "swap_usada_mb",
            "disco_lectura_mbs", "disco_escritura_mbs",
            "red_bajada_kbs", "red_subida_kbs", "procesos", "temperatura_c",
            "proceso", "proceso_cpu_pct", "proceso_ram_mb"]

PROMEDIAR = ["cpu_pct", "ram_usada_mb", "disco_lectura_mbs",
             "disco_escritura_mbs", "procesos", "proceso_cpu_pct", "proceso_ram_mb"]


class MedidorProceso:
    """Suma CPU y RAM de los procesos cuyo nombre contiene el texto dado (p. ej. VirtualBoxVM)."""

    def __init__(self, nombre, nucleos):
        self.nombre = nombre.lower()
        self.nucleos = nucleos
        self.procesos = {}

    def medir(self):
        vistos = set()
        cpu = ram = 0.0
        for p in psutil.process_iter(["name"]):
            try:
                if self.nombre not in (p.info["name"] or "").lower():
                    continue
                vistos.add(p.pid)
                if p.pid not in self.procesos:
                    # Proceso nuevo: objeto propio (psutil reutiliza los de process_iter y el
                    # monitor también los usa) y primera lectura de referencia
                    propio = psutil.Process(p.pid)
                    propio.cpu_percent(None)
                    self.procesos[p.pid] = propio
                    ram += propio.memory_info().rss / MB
                    continue
                proc = self.procesos[p.pid]
                cpu += proc.cpu_percent(None) / self.nucleos
                ram += proc.memory_info().rss / MB
            except psutil.Error:
                continue
        self.procesos = {pid: pr for pid, pr in self.procesos.items() if pid in vistos}
        return round(cpu, 1), round(ram, 1)


def main():
    parser = argparse.ArgumentParser(description="Registrar métricas en CSV")
    parser.add_argument("--escenario", required=True, help="E0, E1, E2, E3, E4 o E5")
    parser.add_argument("--segundos", type=int, default=300)
    parser.add_argument("--repeticion", type=int, default=1)
    parser.add_argument("--lugar", choices=["invitado", "anfitrion"], default="invitado",
                        help="invitado = dentro de la MV; anfitrion = la laptop que ejecuta VirtualBox")
    parser.add_argument("--mv", default="", help="Sistema de la MV que se está midiendo, p. ej. Windows11 o Ubuntu (solo en el anfitrión)")
    parser.add_argument("--proceso", default="", help="Nombre del proceso a medir, p. ej. VirtualBoxVM")
    args = parser.parse_args()

    monitor = Monitor()
    medidor = MedidorProceso(args.proceso, monitor.nucleos) if args.proceso else None
    if medidor:
        medidor.medir()

    # Base de datos: registra el equipo y abre una sesión nueva
    con = db.conectar()
    ram_total = round(psutil.virtual_memory().total / MB)
    equipo_id = db.obtener_equipo(con, monitor.equipo, monitor.so, monitor.nucleos, ram_total)

    os.makedirs("resultados", exist_ok=True)
    so = monitor.so if args.lugar == "invitado" else f"Anfitrion {monitor.so}" + (f" - MV {args.mv}" if args.mv else "")
    so_archivo = so.replace(" ", "_").replace("/", "-")
    nombre = (f"resultados/{so_archivo}_{args.escenario}_rep{args.repeticion}_"
              f"{time.strftime('%Y%m%d_%H%M%S')}.csv")
    # La sesión guarda el nombre del CSV para que resumen.py --importar no la duplique
    sesion_id = db.crear_sesion(con, equipo_id, args.escenario, args.repeticion, args.lugar,
                                args.mv, args.proceso, "registrar", notas=os.path.basename(nombre))

    print(f"Registrando {args.escenario} en {so} ({args.lugar}) durante {args.segundos} s ...")
    print("Ctrl+C para detener antes de tiempo (lo registrado hasta ese momento se guarda).")
    filas = []
    try:
        with open(nombre, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=COLUMNAS, extrasaction="ignore")
            escritor.writeheader()
            for segundo in range(1, args.segundos + 1):
                time.sleep(1)
                muestra = monitor.tomar_muestra()
                muestra.update({"so": so, "lugar": args.lugar, "escenario": args.escenario,
                                "repeticion": args.repeticion, "proceso": args.proceso})
                if medidor:
                    muestra["proceso_cpu_pct"], muestra["proceso_ram_mb"] = medidor.medir()
                escritor.writerow(muestra)
                db.guardar_medicion(con, sesion_id, muestra)
                filas.append(muestra)
                if segundo % 10 == 0:
                    extra = (f" | {args.proceso}: CPU {muestra['proceso_cpu_pct']}% RAM {muestra['proceso_ram_mb']} MB"
                             if medidor else "")
                    print(f"  {segundo:>4} s | CPU {muestra['cpu_pct']:5.1f}% | "
                          f"RAM {muestra['ram_usada_mb']} MB | procesos {muestra['procesos']}{extra}")
    except KeyboardInterrupt:
        print("\nDetenido por el usuario.")
    finally:
        db.cerrar_sesion(con, sesion_id)
        con.close()

    if not filas:
        print("No se registró ninguna muestra.")
        return
    print(f"\nGuardado en {nombre} y en la base de datos (sesión {sesion_id})")
    print("Promedios:")
    for clave in PROMEDIAR:
        valores = [f[clave] for f in filas if f.get(clave) not in (None, "")]
        if valores:
            print(f"  {clave:22} {sum(valores) / len(valores):10.2f}")


if __name__ == "__main__":
    main()
