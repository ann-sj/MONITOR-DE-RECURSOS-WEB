-- =====================================================================
-- Base de datos del Monitor web de recursos (SQLite)
-- Proyecto: Monitor web en tiempo real para medir el consumo de recursos
--           de máquinas virtuales · Sistemas Operativos I · FICCT UAGRM
-- =====================================================================

PRAGMA foreign_keys = ON;

-- Cada computadora o máquina virtual que se mide
CREATE TABLE IF NOT EXISTS equipos (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre          TEXT    NOT NULL,              -- nombre del equipo (hostname)
    so              TEXT    NOT NULL,              -- p. ej. "Windows 11" o "Ubuntu 24.04.3 LTS"
    nucleos         INTEGER NOT NULL,
    ram_total_mb    INTEGER NOT NULL,
    registrado_en   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (nombre, so)
);

-- Una sesión = una corrida de un escenario (E0..E5) con su repetición
CREATE TABLE IF NOT EXISTS sesiones (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    equipo_id       INTEGER NOT NULL REFERENCES equipos(id) ON DELETE CASCADE,
    lugar           TEXT    NOT NULL DEFAULT 'invitado'
                            CHECK (lugar IN ('invitado', 'anfitrion')),
    escenario       TEXT    NOT NULL,              -- E0 línea base, E1 reposo ... E5 carga
    repeticion      INTEGER NOT NULL DEFAULT 1 CHECK (repeticion >= 1),
    mv              TEXT    NOT NULL DEFAULT '',   -- MV medida desde el anfitrión (Windows11, Ubuntu)
    proceso         TEXT    NOT NULL DEFAULT '',   -- proceso medido aparte (VirtualBoxVM)
    origen          TEXT    NOT NULL DEFAULT 'registrar'
                            CHECK (origen IN ('registrar', 'dashboard', 'csv')),
    notas           TEXT    NOT NULL DEFAULT '',
    inicio          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    fin             TEXT                           -- NULL mientras la sesión está en curso
);

-- Una fila por segundo
CREATE TABLE IF NOT EXISTS mediciones (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    sesion_id            INTEGER NOT NULL REFERENCES sesiones(id) ON DELETE CASCADE,
    marca_tiempo         TEXT    NOT NULL,
    cpu_pct              REAL    NOT NULL CHECK (cpu_pct BETWEEN 0 AND 100),
    ram_usada_mb         INTEGER NOT NULL,
    ram_pct              REAL    NOT NULL,
    swap_usada_mb        INTEGER NOT NULL DEFAULT 0,
    disco_lectura_mbs    REAL    NOT NULL DEFAULT 0,
    disco_escritura_mbs  REAL    NOT NULL DEFAULT 0,
    red_bajada_kbs       REAL    NOT NULL DEFAULT 0,
    red_subida_kbs       REAL    NOT NULL DEFAULT 0,
    procesos             INTEGER NOT NULL,
    temperatura_c        REAL,                     -- NULL si no hay sensor (Windows, MV)
    proceso_cpu_pct      REAL,                     -- solo si la sesión mide un proceso
    proceso_ram_mb       REAL
);

CREATE INDEX IF NOT EXISTS idx_mediciones_sesion ON mediciones (sesion_id);
CREATE INDEX IF NOT EXISTS idx_sesiones_equipo   ON sesiones (equipo_id);

-- Resumen por sesión: promedios y máximos
CREATE VIEW IF NOT EXISTS v_sesiones AS
SELECT  s.id, e.nombre AS equipo, e.so, s.lugar, s.escenario, s.repeticion, s.mv, s.proceso,
        s.origen, s.inicio, s.fin,
        COUNT(m.id)                              AS muestras,
        ROUND(AVG(m.cpu_pct), 2)                 AS cpu_prom,
        ROUND(MAX(m.cpu_pct), 2)                 AS cpu_max,
        ROUND(AVG(m.ram_usada_mb), 1)            AS ram_prom_mb,
        ROUND(MAX(m.ram_usada_mb), 1)            AS ram_max_mb,
        ROUND(AVG(m.disco_lectura_mbs), 2)       AS lectura_prom_mbs,
        ROUND(AVG(m.disco_escritura_mbs), 2)     AS escritura_prom_mbs,
        ROUND(AVG(m.procesos), 0)                AS procesos_prom,
        ROUND(AVG(m.proceso_cpu_pct), 2)         AS proceso_cpu_prom,
        ROUND(AVG(m.proceso_ram_mb), 1)          AS proceso_ram_prom_mb
FROM sesiones s
JOIN equipos e        ON e.id = s.equipo_id
LEFT JOIN mediciones m ON m.sesion_id = s.id
GROUP BY s.id;

-- Resumen para la investigación: promedio de las repeticiones por sistema y escenario
CREATE VIEW IF NOT EXISTS v_resumen AS
SELECT  so, lugar, mv, escenario,
        COUNT(*)                                 AS repeticiones,
        SUM(muestras)                            AS muestras,
        ROUND(AVG(cpu_prom), 2)                  AS cpu_prom,
        ROUND(AVG(ram_prom_mb), 1)               AS ram_prom_mb,
        ROUND(AVG(lectura_prom_mbs), 2)          AS lectura_prom_mbs,
        ROUND(AVG(escritura_prom_mbs), 2)        AS escritura_prom_mbs,
        ROUND(AVG(procesos_prom), 0)             AS procesos_prom,
        ROUND(AVG(proceso_cpu_prom), 2)          AS proceso_cpu_prom,
        ROUND(AVG(proceso_ram_prom_mb), 1)       AS proceso_ram_prom_mb
FROM v_sesiones
WHERE muestras > 0
GROUP BY so, lugar, mv, escenario
ORDER BY escenario, so;
