# Monitor web de recursos para máquinas virtuales

Proyecto de Sistemas Operativos I. FICCT, UAGRM.

Es un dashboard web en tiempo real que muestra CPU, RAM, disco, red y procesos de uno o varios equipos, y guarda las mediciones en una base de datos SQLite. El mismo código funciona en Windows y en Linux, dentro de las máquinas virtuales y en el anfitrión.

## Estructura del proyecto

```
monitor-web/
├── app.py               Servidor web Flask: dashboard, historial y API
├── metricas.py          Lectura de recursos con psutil (una muestra por segundo)
├── db.py                Acceso a la base de datos SQLite
├── registrar.py         Registra un escenario en la BD y en un CSV
├── resumen.py           Promedios por sistema y escenario -> resumen.csv
├── requirements.txt     Librerías necesarias (flask, psutil)
├── database/
│   └── schema.sql       Script que crea las tablas y las vistas
├── templates/
│   ├── index.html       Dashboard en tiempo real
│   └── historial.html   Sesiones guardadas y gráficas
├── tests/
│   └── test_monitor.py  Pruebas automáticas
├── docs/
│   └── base_de_datos.md Modelo entidad-relación y diccionario de datos
├── .vscode/             Configuración lista para Visual Studio Code
└── data/monitor.db      Base de datos (se crea sola al ejecutar)
```

## Cómo abrirlo y ejecutarlo en Visual Studio Code

### 1. Instalar lo necesario (una sola vez)

1. **Python 3.10 o superior**
   - Windows: descárgalo de python.org. En el instalador marca **"Add python.exe to PATH"**.
   - Ubuntu: ya viene instalado. Instala también el módulo de entornos virtuales con `sudo apt install python3-venv`.
2. **Visual Studio Code**, desde code.visualstudio.com.

### 2. Abrir el proyecto

1. Descomprime `monitor-web.zip`, por ejemplo en `Documentos`.
2. En VS Code: **Archivo → Abrir carpeta…** y elige la carpeta `monitor-web`. Abre la carpeta, no un archivo suelto.
3. Si pregunta si confías en los autores, elige **Sí, confío**.
4. Abajo a la derecha aparecerá un aviso para instalar las extensiones recomendadas: **Python**, **Python Debugger** y **SQLite Viewer**. Pulsa **Instalar**.

### 3. Crear el entorno virtual e instalar las librerías

1. Pulsa `Ctrl+Shift+P`, escribe **Python: Create Environment** y elige **Venv**.
2. Elige tu Python y marca `requirements.txt` cuando lo pregunte. VS Code crea la carpeta `.venv` e instala Flask y psutil.

Si prefieres hacerlo a mano, abre la terminal con `` Ctrl+` `` y escribe:

```
# Windows
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Ubuntu
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Si Windows no deja activar el entorno por la política de scripts, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` en PowerShell.

### 4. Ejecutar

1. Ve al panel **Ejecutar y depurar** (`Ctrl+Shift+D`).
2. Elige **"1. Monitor web (dashboard en localhost:5000)"** y pulsa **F5**.
3. Abre http://localhost:5000 en el navegador.
4. Si el Firewall de Windows pregunta, permite el acceso en **Redes privadas**.

Hay otras configuraciones en el mismo menú: registrar un escenario, registrar en el anfitrión, ver el resumen y ver las sesiones de la base de datos.

### 5. Ver la base de datos

- **Desde la web:** abre http://localhost:5000/historial. Muestra el resumen, las sesiones y las gráficas de cada una.
- **Desde VS Code:** haz clic en `data/monitor.db`. Con la extensión SQLite Viewer verás las tablas `equipos`, `sesiones` y `mediciones` y las vistas `v_sesiones` y `v_resumen`.
- **Desde la terminal:** `python db.py --sesiones --resumen`.

### 6. Ejecutar las pruebas

En el panel **Pruebas** (ícono del matraz), pulsa **Ejecutar todas**. También puedes usar la terminal:

```
python -m unittest discover -s tests -v
```

Son 11 pruebas y usan una base de datos temporal, así que no tocan tus datos.

## Cómo grabar mediciones

**Opción A: desde el dashboard.** En la barra **Grabar en la base de datos** elige el escenario, la repetición y el lugar, y pulsa **Iniciar grabación**. Al pulsar **Detener**, la sesión queda guardada con sus promedios.

**Opción B: desde la terminal, con duración exacta** (recomendada para la investigación):

```
# Dentro de la MV
python registrar.py --escenario E1 --segundos 300 --repeticion 1

# En el anfitrión, midiendo también el proceso de VirtualBox
python registrar.py --escenario E1 --segundos 300 --repeticion 1 --lugar anfitrion --mv Windows11 --proceso VirtualBoxVM

# Línea base del anfitrión, con las MV apagadas
python registrar.py --escenario E0 --segundos 300 --lugar anfitrion
```

Cada registro se guarda en `data/monitor.db` y además en un CSV dentro de `resultados/`.

**Juntar los datos de varias MV:** cada MV tiene su propia base de datos. Copia los CSV de `resultados/` de cada MV a la carpeta `resultados/` del equipo donde harás el análisis y ejecuta:

```
python resumen.py --importar resultados
```

Si importas el mismo archivo dos veces, no se duplica.

## Escenarios

E0 línea base (anfitrión sin MV) · E1 reposo · E2 navegador · E3 ofimática · E4 video · E5 carga intensa.

## Notas

- **Temperatura:** psutil solo la lee en Linux con sensores físicos. En Windows y dentro de las MV aparece "no disponible".
- **RAM usada:** es total menos disponible, para que la cifra sea comparable entre Windows y Linux.
- **Costo de una MV en el anfitrión:** la RAM del anfitrión con la MV encendida menos la de E0. En `docs/base_de_datos.md` está la consulta SQL que lo calcula.
- **Ver una MV desde el dashboard del anfitrión:** pon la red de la MV en modo **Adaptador puente** o **Solo anfitrión** y agrega su IP con **Agregar equipo**.

## Publicar el monitor con un enlace (Render, gratis)

1. Crear una cuenta en https://github.com y un repositorio nuevo, por ejemplo `monitor-recursos-so1` (público).
2. En el repositorio: **Add file → Upload files**, arrastrar todo el contenido de esta carpeta (no la carpeta `data/`) y pulsar **Commit changes**.
3. Crear una cuenta en https://render.com entrando con GitHub.
4. En Render: **New + → Blueprint**, elegir el repositorio y pulsar **Apply**. Render lee `render.yaml`, instala las dependencias y ejecuta `python app.py`.
5. Al terminar (unos 3 minutos) aparece el enlace, del tipo `https://monitor-recursos-so1.onrender.com`. Ese enlace se envía.

Notas:
- El monitor publicado mide el servidor de Render, no la MV del estudiante. Sirve para mostrar el sistema funcionando: dashboard, grabación, historial, CSV y resumen.
- El historial ya trae las sesiones reales E1 y E5 (carpeta `datos_ejemplo/`).
- En el plan gratuito el servicio se duerme tras 15 minutos sin visitas; la primera carga después tarda cerca de un minuto. Las grabaciones nuevas se borran cuando el servicio se reinicia.
- Para medir una MV real, se ejecuta `python app.py` dentro de la MV y se abre `http://localhost:5000`.
