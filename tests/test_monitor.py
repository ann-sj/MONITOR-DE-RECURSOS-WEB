"""
Pruebas automáticas del monitor y de la base de datos.

Ejecutar desde la carpeta del proyecto:
    python -m unittest discover -s tests -v
En VS Code: panel "Pruebas" (ícono del matraz) -> Ejecutar todas.
"""
import csv
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Cada ejecución de pruebas usa una base de datos temporal, nunca data/monitor.db
_TMP = tempfile.mkdtemp()
os.environ["MONITOR_BD"] = os.path.join(_TMP, "prueba.db")

import db  # noqa: E402
from metricas import Monitor  # noqa: E402


class PruebasMetricas(unittest.TestCase):
    def test_muestra_tiene_todos_los_campos(self):
        m = Monitor().tomar_muestra()
        for campo in ("cpu_pct", "ram_usada_mb", "ram_total_mb", "procesos", "disco_lectura_mbs", "top_procesos"):
            self.assertIn(campo, m)

    def test_valores_en_rango(self):
        mon = Monitor()
        time.sleep(1)
        m = mon.tomar_muestra()
        self.assertTrue(0 <= m["cpu_pct"] <= 100)
        self.assertTrue(0 < m["ram_usada_mb"] <= m["ram_total_mb"])
        self.assertGreater(m["procesos"], 0)
        self.assertEqual(len(m["cpu_por_nucleo"]), m["nucleos"])


class PruebasBaseDeDatos(unittest.TestCase):
    def setUp(self):
        self.con = db.conectar()

    def tearDown(self):
        self.con.close()

    def _muestra(self, cpu, ram):
        return {"marca_tiempo": "2026-11-21 10:00:00", "cpu_pct": cpu, "ram_usada_mb": ram, "ram_pct": 10,
                "swap_usada_mb": 0, "disco_lectura_mbs": 0, "disco_escritura_mbs": 0.5,
                "red_bajada_kbs": 0, "red_subida_kbs": 0, "procesos": 70, "temperatura_c": None}

    def test_sesion_y_promedios(self):
        equipo = db.obtener_equipo(self.con, "pc-prueba", "Ubuntu 24.04", 2, 8000)
        sesion = db.crear_sesion(self.con, equipo, "E1", 1)
        for cpu, ram in ((10, 400), (20, 500), (30, 600)):
            db.guardar_medicion(self.con, sesion, self._muestra(cpu, ram))
        db.cerrar_sesion(self.con, sesion)
        s = db.obtener_sesion(self.con, sesion)
        self.assertEqual(s["muestras"], 3)
        self.assertAlmostEqual(s["cpu_prom"], 20)
        self.assertAlmostEqual(s["ram_prom_mb"], 500)
        self.assertEqual(s["cpu_max"], 30)
        self.assertIsNotNone(s["fin"])

    def test_equipo_no_se_duplica(self):
        a = db.obtener_equipo(self.con, "pc-x", "Windows 11", 4, 8000)
        b = db.obtener_equipo(self.con, "pc-x", "Windows 11", 4, 8000)
        self.assertEqual(a, b)

    def test_resumen_promedia_repeticiones(self):
        equipo = db.obtener_equipo(self.con, "pc-r", "SO-Resumen", 2, 4000)
        for rep, cpu in ((1, 10), (2, 30)):
            s = db.crear_sesion(self.con, equipo, "E9", rep)
            db.guardar_medicion(self.con, s, self._muestra(cpu, 1000))
        fila = [r for r in db.resumen(self.con) if r["so"] == "SO-Resumen"][0]
        self.assertEqual(fila["repeticiones"], 2)
        self.assertAlmostEqual(fila["cpu_prom"], 20)

    def test_cpu_fuera_de_rango_se_rechaza(self):
        equipo = db.obtener_equipo(self.con, "pc-c", "SO-C", 2, 4000)
        s = db.crear_sesion(self.con, equipo, "E1")
        with self.assertRaises(Exception):
            db.guardar_medicion(self.con, s, self._muestra(150, 100))

    def test_borrar_sesion_borra_mediciones(self):
        equipo = db.obtener_equipo(self.con, "pc-b", "SO-B", 2, 4000)
        s = db.crear_sesion(self.con, equipo, "E1")
        db.guardar_medicion(self.con, s, self._muestra(5, 100))
        db.borrar_sesion(self.con, s)
        self.assertEqual(db.mediciones_de_sesion(self.con, s), [])

    def test_importar_csv_sin_duplicar(self):
        ruta = os.path.join(_TMP, "Ubuntu_E1_rep1_prueba.csv")
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["marca_tiempo", "equipo", "so", "lugar", "escenario", "repeticion",
                                              "cpu_pct", "ram_usada_mb", "ram_pct", "swap_usada_mb",
                                              "disco_lectura_mbs", "disco_escritura_mbs", "red_bajada_kbs",
                                              "red_subida_kbs", "procesos", "temperatura_c", "proceso",
                                              "proceso_cpu_pct", "proceso_ram_mb"])
            w.writeheader()
            for i in range(5):
                w.writerow({"marca_tiempo": f"2026-11-21 10:00:0{i}", "equipo": "vm", "so": "Ubuntu",
                            "lugar": "invitado", "escenario": "E1", "repeticion": 1, "cpu_pct": 2,
                            "ram_usada_mb": 430, "ram_pct": 5, "swap_usada_mb": 0, "disco_lectura_mbs": 0,
                            "disco_escritura_mbs": 0, "red_bajada_kbs": 0, "red_subida_kbs": 0,
                            "procesos": 70, "temperatura_c": "", "proceso": "", "proceso_cpu_pct": "",
                            "proceso_ram_mb": ""})
        sesion, n = db.importar_csv(self.con, ruta)
        self.assertEqual(n, 5)
        otra, n2 = db.importar_csv(self.con, ruta)
        self.assertEqual((otra, n2), (sesion, 0))


class PruebasAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as aplicacion
        cls.app = aplicacion.app.test_client()
        time.sleep(1.5)   # esperar la primera muestra del hilo del monitor

    def test_metricas(self):
        r = self.app.get("/api/metricas")
        self.assertEqual(r.status_code, 200)
        self.assertIn("cpu_pct", r.get_json())
        self.assertEqual(r.headers["Access-Control-Allow-Origin"], "*")

    def test_paginas(self):
        self.assertEqual(self.app.get("/").status_code, 200)
        self.assertEqual(self.app.get("/historial").status_code, 200)

    def test_grabar_desde_el_dashboard(self):
        r = self.app.post("/api/grabacion/iniciar", json={"escenario": "E1", "repeticion": 1})
        self.assertEqual(r.status_code, 200)
        sesion = r.get_json()["sesion_id"]
        self.assertEqual(self.app.post("/api/grabacion/iniciar", json={}).status_code, 409)
        time.sleep(3.2)
        r = self.app.post("/api/grabacion/detener")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(r.get_json()["sesion"]["muestras"], 2)
        r = self.app.get(f"/api/sesiones/{sesion}/csv")
        self.assertIn("cpu_pct", r.get_data(as_text=True).splitlines()[0])
        self.assertEqual(self.app.post("/api/grabacion/detener").status_code, 409)


if __name__ == "__main__":
    unittest.main(verbosity=2)
