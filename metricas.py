"""
metricas.py - Lectura de recursos del sistema con psutil.
Funciona igual en Windows y en Linux.

Proyecto: Monitor web de recursos para máquinas virtuales
Sistemas Operativos I - FICCT UAGRM
"""

import platform
import socket
import threading
import time
from collections import deque

import psutil

MB = 1024 * 1024


def nombre_so():
    """Devuelve un nombre legible del sistema operativo."""
    sistema = platform.system()
    if sistema == "Windows":
        version = platform.version()          # ej. 10.0.22631
        build = int(version.split(".")[-1]) if version.split(".")[-1].isdigit() else 0
        return "Windows 11" if build >= 22000 else f"Windows {platform.release()}"
    if sistema == "Linux":
        try:
            info = platform.freedesktop_os_release()
            return info.get("PRETTY_NAME", "Linux")
        except (OSError, AttributeError):
            return "Linux"
    return f"{sistema} {platform.release()}"


def leer_temperatura():
    """Temperatura máxima de la CPU en °C. En Windows psutil no la ofrece: devuelve None."""
    if not hasattr(psutil, "sensors_temperatures"):
        return None
    try:
        sensores = psutil.sensors_temperatures()
    except Exception:
        return None
    if not sensores:
        return None
    for clave in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
        if clave in sensores and sensores[clave]:
            return round(max(s.current for s in sensores[clave]), 1)
    primero = next(iter(sensores.values()))
    return round(max(s.current for s in primero), 1) if primero else None


def leer_swap_mb():
    """Swap usada en MB. En Windows psutil la lee con los contadores de rendimiento (PDH);
    si están deshabilitados devuelve 0 en lugar de detener el monitor."""
    try:
        return round(psutil.swap_memory().used / MB)
    except Exception:
        return 0


class Monitor:
    """Toma una muestra por segundo en un hilo aparte y guarda el historial."""

    def __init__(self, intervalo=1.0, historial=300):
        self.intervalo = intervalo
        self.historial = deque(maxlen=historial)
        self.ultima = None
        self.al_tomar_muestra = None        # función opcional que recibe cada muestra (p. ej. guardar en la BD)
        self._lock = threading.Lock()
        try:
            self._disco_prev = psutil.disk_io_counters()
        except Exception:
            self._disco_prev = None
        self._red_prev = psutil.net_io_counters()
        self._t_prev = time.time()
        self.equipo = socket.gethostname()
        self.so = nombre_so()
        self.nucleos = psutil.cpu_count(logical=True) or 1
        psutil.cpu_percent(interval=None)                  # primera lectura de referencia
        for p in psutil.process_iter():                     # preparar cpu_percent por proceso
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass

    def iniciar(self):
        hilo = threading.Thread(target=self._bucle, daemon=True)
        hilo.start()
        return self

    def _bucle(self):
        while True:
            time.sleep(self.intervalo)
            try:
                muestra = self.tomar_muestra()
            except Exception as error:                      # nunca detener el monitor
                print("Error al leer métricas:", error)
                continue
            with self._lock:
                self.ultima = muestra
                self.historial.append(muestra)
            if self.al_tomar_muestra:
                try:
                    self.al_tomar_muestra(muestra)
                except Exception as error:
                    print("Error al guardar la muestra:", error)

    def _top_procesos(self, cantidad=5):
        procesos = []
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                cpu = p.cpu_percent(None) / self.nucleos
                mem = p.info["memory_info"].rss / MB if p.info["memory_info"] else 0
                nombre = p.info["name"] or "?"
                if nombre.lower() in ("system idle process", "idle"):
                    continue
                procesos.append({"nombre": nombre, "pid": p.pid,
                                 "cpu": round(cpu, 1), "ram_mb": round(mem, 1)})
            except psutil.Error:
                continue
        procesos.sort(key=lambda x: (x["cpu"], x["ram_mb"]), reverse=True)
        return procesos[:cantidad], len(procesos)

    def tomar_muestra(self):
        ahora = time.time()
        dt = max(ahora - self._t_prev, 0.001)

        ram = psutil.virtual_memory()
        swap_mb = leer_swap_mb()
        try:
            disco = psutil.disk_io_counters()
        except Exception:                                   # contadores de disco deshabilitados
            disco = None
        red = psutil.net_io_counters()
        raiz = "C:\\" if platform.system() == "Windows" else "/"
        espacio = psutil.disk_usage(raiz)

        hay_disco = disco is not None and self._disco_prev is not None
        lectura = (disco.read_bytes - self._disco_prev.read_bytes) / MB / dt if hay_disco else 0
        escritura = (disco.write_bytes - self._disco_prev.write_bytes) / MB / dt if hay_disco else 0
        bajada = (red.bytes_recv - self._red_prev.bytes_recv) / 1024 / dt
        subida = (red.bytes_sent - self._red_prev.bytes_sent) / 1024 / dt
        self._disco_prev, self._red_prev, self._t_prev = disco, red, ahora

        top, total_procesos = self._top_procesos()

        return {
            "marca_tiempo": time.strftime("%Y-%m-%d %H:%M:%S"),
            "equipo": self.equipo,
            "so": self.so,
            "nucleos": self.nucleos,
            "cpu_pct": psutil.cpu_percent(interval=None),
            "cpu_por_nucleo": psutil.cpu_percent(interval=None, percpu=True),
            "ram_total_mb": round(ram.total / MB),
            # "usada" = total - disponible: comparable entre Windows y Linux
            "ram_usada_mb": round((ram.total - ram.available) / MB),
            "ram_pct": ram.percent,
            "swap_usada_mb": swap_mb,
            "disco_lectura_mbs": round(max(lectura, 0), 2),
            "disco_escritura_mbs": round(max(escritura, 0), 2),
            "disco_uso_pct": espacio.percent,
            "red_bajada_kbs": round(max(bajada, 0), 1),
            "red_subida_kbs": round(max(subida, 0), 1),
            "procesos": total_procesos,
            "temperatura_c": leer_temperatura(),
            "encendido_min": round((ahora - psutil.boot_time()) / 60),
            "top_procesos": top,
        }

    def datos(self):
        with self._lock:
            return self.ultima, list(self.historial)
