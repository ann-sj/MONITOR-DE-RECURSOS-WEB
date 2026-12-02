"""
app.py - servidor Flask del monitor

    python app.py   y abrir http://localhost:5000
    desde otra PC de la red: http://<ip-de-esta-pc>:5000

/ = dashboard en vivo, /historial = lo que se grabo en la BD
"""
import csv
import glob
import io
import os
import threading

import psutil
from flask import Flask, Response, jsonify, render_template, request

import db
from metricas import MB, Monitor

app = Flask(__name__)
monitor = Monitor(intervalo=1.0, historial=300)

# ------------------------------------------------------------------ grabación
_grabacion = {"sesion_id": None, "equipo_id": None}
_lock_grabacion = threading.Lock()
_con_hilo = threading.local()


def _con():
    # sqlite da error si se usa una conexion desde otro hilo, asi que cada hilo abre la suya
    if not hasattr(_con_hilo, "con"):
        _con_hilo.con = db.conectar()
    return _con_hilo.con


def _guardar_si_graba(muestra):
    with _lock_grabacion:
        sesion = _grabacion["sesion_id"]
    if sesion:
        db.guardar_medicion(_con(), sesion, muestra)


monitor.al_tomar_muestra = _guardar_si_graba
monitor.iniciar()


def _cargar_ejemplos():
    # si la BD esta vacia cargamos los CSV de datos_ejemplo/ (mediciones reales nuestras)
    # para que el historial no salga vacio, sobre todo en Render
    carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos_ejemplo")
    con = db.conectar()
    if not db.listar_sesiones(con):
        for ruta in sorted(glob.glob(os.path.join(carpeta, "*.csv"))):
            db.importar_csv(con, ruta)
    con.close()


_cargar_ejemplos()


@app.after_request
def permitir_otros_equipos(respuesta):
    # CORS: sin esto el dashboard no podia leer los datos de la MV desde el anfitrion
    respuesta.headers["Access-Control-Allow-Origin"] = "*"
    respuesta.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return respuesta


# ------------------------------------------------------------------ páginas
@app.route("/")
def dashboard():
    return render_template("index.html")


@app.route("/historial")
def historial():
    return render_template("historial.html")


# ------------------------------------------------------------------ API en vivo
@app.route("/api/metricas")
def api_metricas():
    ultima, _ = monitor.datos()
    if ultima is None:
        return jsonify({"estado": "iniciando"}), 503
    with _lock_grabacion:
        ultima = dict(ultima, grabando=_grabacion["sesion_id"])
    return jsonify(ultima)


@app.route("/api/historial")
def api_historial():
    _, historial_mem = monitor.datos()
    ligero = [{k: v for k, v in m.items() if k not in ("top_procesos", "cpu_por_nucleo")}
              for m in historial_mem]
    return jsonify(ligero)


# ------------------------------------------------------------------ API de la base de datos
@app.route("/api/grabacion", methods=["GET"])
def estado_grabacion():
    with _lock_grabacion:
        sesion = _grabacion["sesion_id"]
    return jsonify({"grabando": bool(sesion), "sesion": db.obtener_sesion(_con(), sesion) if sesion else None})


@app.route("/api/grabacion/iniciar", methods=["POST"])
def iniciar_grabacion():
    datos = request.get_json(silent=True) or {}
    escenario = (datos.get("escenario") or "E1").strip()[:10]
    try:
        repeticion = max(1, int(datos.get("repeticion") or 1))
    except ValueError:
        repeticion = 1
    lugar = datos.get("lugar") if datos.get("lugar") in ("invitado", "anfitrion") else "invitado"
    mv = (datos.get("mv") or "").strip()[:30]
    notas = (datos.get("notas") or "").strip()[:200]
    with _lock_grabacion:
        if _grabacion["sesion_id"]:
            return jsonify({"error": "Ya hay una grabación en curso"}), 409
        con = _con()
        equipo = db.obtener_equipo(con, monitor.equipo, monitor.so, monitor.nucleos,
                                   round(psutil.virtual_memory().total / MB))
        _grabacion["sesion_id"] = db.crear_sesion(con, equipo, escenario, repeticion, lugar, mv,
                                                  "", "dashboard", notas)
        sesion = _grabacion["sesion_id"]
    return jsonify({"grabando": True, "sesion_id": sesion})


@app.route("/api/grabacion/detener", methods=["POST"])
def detener_grabacion():
    with _lock_grabacion:
        sesion = _grabacion["sesion_id"]
        _grabacion["sesion_id"] = None
    if not sesion:
        return jsonify({"error": "No hay una grabación en curso"}), 409
    db.cerrar_sesion(_con(), sesion)
    return jsonify({"grabando": False, "sesion": db.obtener_sesion(_con(), sesion)})


@app.route("/api/sesiones")
def api_sesiones():
    return jsonify(db.listar_sesiones(_con()))


@app.route("/api/sesiones/<int:sesion_id>")
def api_sesion(sesion_id):
    sesion = db.obtener_sesion(_con(), sesion_id)
    if not sesion:
        return jsonify({"error": "Sesión no encontrada"}), 404
    return jsonify({"sesion": sesion, "mediciones": db.mediciones_de_sesion(_con(), sesion_id)})


@app.route("/api/sesiones/<int:sesion_id>", methods=["DELETE"])
def api_borrar_sesion(sesion_id):
    with _lock_grabacion:
        if _grabacion["sesion_id"] == sesion_id:
            return jsonify({"error": "Detén la grabación antes de borrarla"}), 409
    db.borrar_sesion(_con(), sesion_id)
    return jsonify({"borrada": sesion_id})


@app.route("/api/sesiones/<int:sesion_id>/csv")
def api_sesion_csv(sesion_id):
    filas = db.mediciones_de_sesion(_con(), sesion_id)
    salida = io.StringIO()
    escritor = csv.DictWriter(salida, fieldnames=["sesion_id"] + db.CAMPOS_MEDICION, extrasaction="ignore")
    escritor.writeheader()
    escritor.writerows(filas)
    return Response(salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=sesion_{sesion_id}.csv"})


@app.route("/api/resumen")
def api_resumen():
    return jsonify(db.resumen(_con()))


if __name__ == "__main__":
    print(f"Base de datos: {db.RUTA_BD}")
    puerto = int(os.environ.get("PORT", 5000))   # Render pone su puerto en PORT
    print(f"Monitor iniciado en http://localhost:{puerto}  (Ctrl+C para detener)")
    app.run(host="0.0.0.0", port=puerto, debug=False, threaded=True)
