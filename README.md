Monitor de Recursos en Tiempo Real

Proyecto de Sistemas Operativos I (INF123), FICCT – UAGRM.
Funciona en Windows y en Linux, tanto dentro de una máquina virtual como en la computadora anfitriona.

Dashboard

Qué se necesita
Python 3.10 o superior. En Windows, al instalarlo, hay que marcar la casilla "Add python.exe to PATH"; a nosotros se nos pasó la primera vez y la terminal no encontraba Python.
En Ubuntu, además: sudo apt install python3-venv
Visual Studio Code es opcional, pero el proyecto ya viene configurado para abrirlo ahí.
Cómo ejecutarlo

Abre una terminal dentro de la carpeta del proyecto (la que tiene app.py) y escribe:

Windows

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py

Ubuntu

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py

Luego abre en el navegador:

http://localhost:5000 para ver el dashboard
http://localhost:5000/historial para ver las sesiones guardadas

Para detenerlo, Ctrl + C en la terminal. La próxima vez ya no hace falta instalar nada: solo activar el entorno (.venv\Scripts\activate o source .venv/bin/activate) y ejecutar python app.py.

Cómo grabar una medición

La forma más fácil es desde el mismo dashboard: en la barra Grabar en la base de datos eliges el escenario, pulsas Iniciar grabación y, cuando quieras terminar, Detener.

Si prefieres un tiempo exacto, desde otra terminal (con el entorno activado):

python registrar.py --escenario E1 --segundos 60

Si estás midiendo la computadora física y no una máquina virtual, agrega --lugar anfitrion.

Los escenarios que usamos fueron: E0 el anfitrión con las MV apagadas, E1 reposo, E2 navegador, E3 ofimática, E4 video y E5 carga intensa.

Cada grabación queda en la base de datos (data/monitor.db) y también en un CSV dentro de resultados/. Para ver los promedios por escenario:

python resumen.py
Pruebas
python -m unittest discover -s tests -v

Son 11 pruebas y trabajan con una base de datos temporal, así que no tocan tus mediciones.

