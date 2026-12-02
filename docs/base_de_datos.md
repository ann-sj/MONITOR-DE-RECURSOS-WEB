# Base de datos del monitor

- **Motor:** SQLite 3. Es un solo archivo y no necesita instalar un servidor.
- **Archivo:** `data/monitor.db`. Se crea solo la primera vez que se ejecuta `app.py`, `registrar.py` o `db.py`.
- **Script de creación:** `database/schema.sql`.

## Modelo entidad-relación

```mermaid
erDiagram
    EQUIPOS ||--o{ SESIONES : "tiene"
    SESIONES ||--o{ MEDICIONES : "contiene"

    EQUIPOS {
        INTEGER id PK
        TEXT nombre
        TEXT so
        INTEGER nucleos
        INTEGER ram_total_mb
        TEXT registrado_en
    }
    SESIONES {
        INTEGER id PK
        INTEGER equipo_id FK
        TEXT lugar "invitado | anfitrion"
        TEXT escenario "E0..E5"
        INTEGER repeticion
        TEXT mv
        TEXT proceso
        TEXT origen "registrar | dashboard | csv"
        TEXT notas
        TEXT inicio
        TEXT fin
    }
    MEDICIONES {
        INTEGER id PK
        INTEGER sesion_id FK
        TEXT marca_tiempo
        REAL cpu_pct
        INTEGER ram_usada_mb
        REAL ram_pct
        INTEGER swap_usada_mb
        REAL disco_lectura_mbs
        REAL disco_escritura_mbs
        REAL red_bajada_kbs
        REAL red_subida_kbs
        INTEGER procesos
        REAL temperatura_c
        REAL proceso_cpu_pct
        REAL proceso_ram_mb
    }
```

Para ver el diagrama dibujado en VS Code, instala la extensión **Markdown Preview Mermaid Support** y abre esta página con `Ctrl+Shift+V`.

## Diccionario de datos

### equipos

Cada computadora o máquina virtual que se mide.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| id | INTEGER, PK | Identificador |
| nombre | TEXT | Nombre del equipo (hostname) |
| so | TEXT | Sistema operativo, por ejemplo "Windows 11" |
| nucleos | INTEGER | Núcleos lógicos |
| ram_total_mb | INTEGER | Memoria total en MB |
| registrado_en | TEXT | Fecha en que se registró |

La combinación de `nombre` y `so` es única.

### sesiones

Una corrida de un escenario.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| id | INTEGER, PK | Identificador |
| equipo_id | INTEGER, FK → equipos | Equipo medido |
| lugar | TEXT | `invitado` (dentro de la MV) o `anfitrion` |
| escenario | TEXT | E0 línea base, E1 reposo, E2 navegador, E3 ofimática, E4 video, E5 carga |
| repeticion | INTEGER | Número de repetición (1, 2, 3…) |
| mv | TEXT | MV encendida, cuando se mide desde el anfitrión |
| proceso | TEXT | Proceso medido aparte, por ejemplo VirtualBoxVM |
| origen | TEXT | `registrar`, `dashboard` o `csv` (importado) |
| notas | TEXT | Texto libre; en las importaciones guarda el nombre del CSV |
| inicio, fin | TEXT | Fecha y hora; `fin` queda en NULL mientras se graba |

### mediciones

Una fila por segundo.

| Campo | Tipo | Descripción |
| --- | --- | --- |
| id | INTEGER, PK | Identificador |
| sesion_id | INTEGER, FK → sesiones | Sesión a la que pertenece |
| marca_tiempo | TEXT | Fecha y hora de la muestra |
| cpu_pct | REAL | Uso total de CPU, de 0 a 100 |
| ram_usada_mb, ram_pct | INTEGER, REAL | Memoria usada (total menos disponible) |
| swap_usada_mb | INTEGER | Memoria de intercambio usada |
| disco_lectura_mbs, disco_escritura_mbs | REAL | E/S de disco en MB/s |
| red_bajada_kbs, red_subida_kbs | REAL | Red en KB/s |
| procesos | INTEGER | Procesos activos |
| temperatura_c | REAL | NULL si no hay sensor |
| proceso_cpu_pct, proceso_ram_mb | REAL | CPU y RAM del proceso medido (VirtualBoxVM) |

Si se borra una sesión, se borran también sus mediciones (`ON DELETE CASCADE`).

## Vistas

| Vista | Qué muestra |
| --- | --- |
| `v_sesiones` | Una fila por sesión: muestras, CPU promedio y máxima, RAM promedio y máxima, disco, procesos y proceso medido |
| `v_resumen` | Promedio de las repeticiones por sistema, lugar, MV y escenario. Es la tabla de resultados de la investigación |

## Consultas útiles

```sql
-- Resultados de la investigación
SELECT * FROM v_resumen;

-- Comparar la RAM en reposo de cada sistema invitado
SELECT so, ram_prom_mb, procesos_prom FROM v_resumen
WHERE escenario = 'E1' AND lugar = 'invitado';

-- Costo de la MV en el anfitrión: RAM con la MV encendida menos la línea base E0
SELECT r.mv, r.escenario, r.ram_prom_mb - b.ram_prom_mb AS costo_mv_mb
FROM v_resumen r
JOIN v_resumen b ON b.lugar = 'anfitrion' AND b.escenario = 'E0'
WHERE r.lugar = 'anfitrion' AND r.escenario <> 'E0';

-- Segundos con la CPU sobre el 50 % en una sesión
SELECT COUNT(*) FROM mediciones WHERE sesion_id = 1 AND cpu_pct > 50;
```
