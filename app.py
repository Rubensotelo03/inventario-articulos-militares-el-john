import os
import sys
import sqlite3
import io
import time
import datetime
import webbrowser
import threading
import urllib.request
import ctypes
import re
import unicodedata
import difflib
import win32print
import textwrap
import shutil
import glob
from flask import Flask, render_template, request, redirect, url_for, send_file, jsonify

APP_NAME = "ArticulosMilitaresElJohn"

# Recursos del programa
if getattr(sys, "frozen", False):
    base_dir = sys._MEIPASS
else:
    base_dir = os.path.dirname(os.path.abspath(__file__))

template_dir = os.path.join(base_dir, "templates")
static_dir = os.path.join(base_dir, "static")

# Carpeta donde se guardan los datos del usuario
LOCAL_APPDATA = os.getenv("LOCALAPPDATA")

if not LOCAL_APPDATA:
    LOCAL_APPDATA = os.path.dirname(os.path.abspath(__file__))

DATA_DIR = os.path.join(LOCAL_APPDATA, APP_NAME)

os.makedirs(DATA_DIR, exist_ok=True)

DB_NAME = os.path.join(DATA_DIR, "inventario.db")

BACKUPS_DIR = os.path.join(DATA_DIR, "backups")
os.makedirs(BACKUPS_DIR, exist_ok=True)
MAX_BACKUPS = 30  # cuántas copias conservar (una por arranque del programa)

app = Flask(
    __name__,
    template_folder=template_dir,
    static_folder=static_dir
)

ARCHIVO_SIMULADOR_TICKETS = os.path.join(DATA_DIR, "simulador_ticket.txt")
ARCHIVO_SIMULADOR_RESUMEN = os.path.join(DATA_DIR, "simulador_resumen.txt")

NOMBRE_IMPRESORA_TICKETS = "GTP582 Printer(2)"
ANCHO_TICKET = 32  # caracteres por línea en papel de 58mm

ESC_INIT = b'\x1B\x40'                  # Reinicia la impresora a su estado por defecto
ESC_CODEPAGE_PC437 = b'\x1B\x74\x00'    # Tabla de caracteres PC437 (incluye á é í ó ú ñ ¿ ¡)
GS_CORTE_PARCIAL = b'\x1D\x56\x42\x00'  # Corte de papel (si tu impresora no tiene cuchilla, se ignora sin error)

CODIGO_AUTO_INICIAL = 300001
def get_db_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def respaldar_base_de_datos():
    """Copia inventario.db a una carpeta de respaldos con fecha/hora en el
    nombre, pero SOLO si ya pasaron 24 horas desde el último respaldo. Así,
    aunque el cajero abra y cierre el programa varias veces en el día (o se
    le olvide cerrarlo y lo dejen abierto), solo se genera una copia real
    por día. Se ejecuta al arrancar el programa. Si algo falla, nunca
    detiene el arranque: solo se imprime el error en consola."""
    if not os.path.exists(DB_NAME):
        return  # primera vez que se usa el programa, no hay nada que respaldar aún

    try:
        backups_existentes = sorted(
            glob.glob(os.path.join(BACKUPS_DIR, "inventario_*.db")),
            key=os.path.getmtime,
            reverse=True
        )

        if backups_existentes:
            ultimo_backup = backups_existentes[0]
            horas_desde_ultimo = (time.time() - os.path.getmtime(ultimo_backup)) / 3600
            if horas_desde_ultimo < 24:
                return  # ya hay un respaldo de hoy, no se hace otro

        marca_tiempo = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        nombre_backup = f"inventario_{marca_tiempo}.db"
        ruta_backup = os.path.join(BACKUPS_DIR, nombre_backup)

        shutil.copy2(DB_NAME, ruta_backup)

        # Limpieza: conserva solo los MAX_BACKUPS más recientes
        backups_existentes = sorted(
            glob.glob(os.path.join(BACKUPS_DIR, "inventario_*.db")),
            key=os.path.getmtime,
            reverse=True
        )
        for backup_viejo in backups_existentes[MAX_BACKUPS:]:
            try:
                os.remove(backup_viejo)
            except Exception as e:
                print(f"⚠️ No se pudo borrar el respaldo viejo '{backup_viejo}': {e}")

    except Exception as e:
        print(f"⚠️ No se pudo crear el respaldo de la base de datos: {e}")

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            codigo_barras TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL,
            cantidad INTEGER NOT NULL DEFAULT 0,
            precio REAL NOT NULL DEFAULT 0.0
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS ventas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            producto_id INTEGER,
            nombre_producto TEXT,
            cantidad INTEGER,
            precio_unitario REAL,
            subtotal REAL,
            fecha_hora TEXT,
            facturado INTEGER DEFAULT 0
        )
    ''')
    # Migración segura: agrega la columna sin borrar ni afectar datos existentes
    try:
        conn.execute("ALTER TABLE ventas ADD COLUMN metodo_pago TEXT DEFAULT 'No especificado'")
    except sqlite3.OperationalError:
        pass  # ya existe, no pasa nada
    try:
        conn.execute("ALTER TABLE ventas ADD COLUMN cancelada INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass  # ya existe, no pasa nada
    conn.execute('''
        CREATE TABLE IF NOT EXISTS config (
            clave TEXT PRIMARY KEY,
            valor TEXT
        )
    ''')
    conn.execute('''
        INSERT OR IGNORE INTO config (clave, valor) VALUES ('siguiente_codigo_auto', ?)
    ''', (str(CODIGO_AUTO_INICIAL),))
    # Folio único por venta (transacción completa, no por producto)
    try:
        conn.execute("ALTER TABLE ventas ADD COLUMN folio_venta TEXT")
    except sqlite3.OperationalError:
        pass  # ya existe, no pasa nada

    # Migración: asigna folios retroactivos a las ventas que se hicieron antes
    # de que existiera el sistema de folios (quedaron con folio_venta en NULL,
    # por lo que eran invisibles en la búsqueda de Cambios y Devoluciones).
    # Se agrupan por fecha_hora IDENTICA, ya que antes todas las líneas de una
    # misma venta se guardaban con el mismo fecha_hora exacto (con segundos).
    # Es seguro ejecutar esto en cada arranque: solo toca filas que sigan en
    # NULL, así que una vez migradas no se vuelven a tocar.
    ventas_sin_folio = conn.execute('''
        SELECT DISTINCT fecha_hora FROM ventas WHERE folio_venta IS NULL ORDER BY fecha_hora ASC
    ''').fetchall()

    if ventas_sin_folio:
        contador_folio_antiguo = 1
        for fila in ventas_sin_folio:
            folio_antiguo = f"OLD-{contador_folio_antiguo:06d}"
            conn.execute(
                "UPDATE ventas SET folio_venta = ? WHERE fecha_hora = ? AND folio_venta IS NULL",
                (folio_antiguo, fila['fecha_hora'])
            )
            contador_folio_antiguo += 1

    conn.execute('''
        INSERT OR IGNORE INTO config (clave, valor) VALUES ('siguiente_folio_venta', '1')
    ''')

    # Tabla separada para cambios y devoluciones: NO se mezcla con "ventas" para
    # que el historial de ventas reales (folios V-/F-) quede intacto. Cada fila es
    # UN artículo (devuelto o nuevo); varias filas comparten el mismo folio_cambio
    # cuando son parte de la misma operación. folio_original enlaza con el folio
    # de la venta que se está ajustando, para trazabilidad, sin importar de qué
    # semana sea esa venta original.
    conn.execute('''
        CREATE TABLE IF NOT EXISTS cambios_devoluciones (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            folio_cambio TEXT,
            folio_original TEXT,
            tipo TEXT NOT NULL,
            producto_id INTEGER,
            nombre_producto TEXT,
            cantidad INTEGER,
            precio_unitario REAL,
            subtotal REAL,
            fecha_hora TEXT,
            metodo_pago TEXT
        )
    ''')
    conn.execute('''
        INSERT OR IGNORE INTO config (clave, valor) VALUES ('siguiente_folio_cambio', '1')
    ''')

    # Como ya tenías un contador guardado de antes (empezando en 100001),
    # el INSERT OR IGNORE de arriba no lo toca. Aquí lo subimos a 300001
    # solo si estaba por debajo, sin afectar productos ya existentes.
    fila = conn.execute("SELECT valor FROM config WHERE clave = 'siguiente_codigo_auto'").fetchone()
    if fila and int(fila['valor']) < CODIGO_AUTO_INICIAL:
        conn.execute("UPDATE config SET valor = ? WHERE clave = 'siguiente_codigo_auto'", (str(CODIGO_AUTO_INICIAL),))

    conn.execute("CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha_hora)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_ventas_folio ON ventas(folio_venta)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cambios_fecha ON cambios_devoluciones(fecha_hora)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cambios_folio_cambio ON cambios_devoluciones(folio_cambio)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cambios_folio_original ON cambios_devoluciones(folio_original)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_cambios_producto_tipo ON cambios_devoluciones(producto_id, tipo)")

    conn.commit()
    conn.close()

def obtener_siguiente_codigo_auto(conn):
    """Lee el contador independiente de códigos automáticos (no se ve afectado
    por códigos grandes que el usuario haya escrito manualmente)."""
    fila = conn.execute("SELECT valor FROM config WHERE clave = 'siguiente_codigo_auto'").fetchone()
    siguiente = int(fila['valor']) if fila else CODIGO_AUTO_INICIAL

    # Por seguridad, si ese número ya existiera en la tabla (p.ej. alguien lo escribió a mano),
    # se avanza hasta encontrar uno libre.
    while conn.execute("SELECT 1 FROM productos WHERE codigo_barras = ?", (str(siguiente),)).fetchone():
        siguiente += 1

    return siguiente

def guardar_siguiente_codigo_auto(conn, valor):
    conn.execute("UPDATE config SET valor = ? WHERE clave = 'siguiente_codigo_auto'", (str(valor),))
def obtener_siguiente_folio(conn):
    fila = conn.execute("SELECT valor FROM config WHERE clave = 'siguiente_folio_venta'").fetchone()
    return int(fila['valor']) if fila else 1

def guardar_siguiente_folio(conn, valor):
    conn.execute("UPDATE config SET valor = ? WHERE clave = 'siguiente_folio_venta'", (str(valor),))

def generar_folio(conn, facturar):
    numero = obtener_siguiente_folio(conn)
    guardar_siguiente_folio(conn, numero + 1)
    prefijo = "F-" if facturar else "V-"
    return f"{prefijo}{numero:06d}"

def obtener_siguiente_folio_cambio(conn):
    fila = conn.execute("SELECT valor FROM config WHERE clave = 'siguiente_folio_cambio'").fetchone()
    return int(fila['valor']) if fila else 1

def guardar_siguiente_folio_cambio(conn, valor):
    conn.execute("UPDATE config SET valor = ? WHERE clave = 'siguiente_folio_cambio'", (str(valor),))

def generar_folio_cambio(conn):
    numero = obtener_siguiente_folio_cambio(conn)
    guardar_siguiente_folio_cambio(conn, numero + 1)
    return f"CD-{numero:06d}"

MESES_ES = ["", "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
            "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

def obtener_rango_semanal(offset=0):
    hoy = datetime.datetime.now()
    dias_al_lunes = hoy.weekday()
    lunes = hoy - datetime.timedelta(days=dias_al_lunes)
    inicio_semana = lunes.replace(hour=9, minute=0, second=0, microsecond=0)

    if hoy < inicio_semana:
        inicio_semana = inicio_semana - datetime.timedelta(days=7)

    inicio_semana += datetime.timedelta(weeks=offset)
    fin_semana = inicio_semana + datetime.timedelta(days=6, hours=23, minutes=59, seconds=59)
    return inicio_semana, fin_semana

def etiqueta_semana(inicio_dt, fin_dt):
    if inicio_dt.month == fin_dt.month:
        return f"Semana del {inicio_dt.day} al {fin_dt.day} de {MESES_ES[fin_dt.month]} {fin_dt.year}"
    return f"Semana del {inicio_dt.day} {MESES_ES[inicio_dt.month][:3]} al {fin_dt.day} {MESES_ES[fin_dt.month][:3]} {fin_dt.year}"

def calcular_resumen_semanal(conn, offset=0):
    """Calcula todo lo necesario para el historial semanal (pantalla y ticket),
    en un solo lugar para que ambos siempre muestren los mismos números.

    Los cambios/devoluciones se suman o restan SIEMPRE en la semana en que se
    hicieron (su propia fecha_hora), sin importar de qué semana sea la venta
    original (folio_original) que están ajustando. Así el histórico de una
    semana que ya cerró nunca cambia."""
    inicio_dt, fin_dt = obtener_rango_semanal(offset)
    etiqueta_periodo = etiqueta_semana(inicio_dt, fin_dt)
    inicio = inicio_dt.strftime("%Y-%m-%d %H:%M:%S")
    fin = fin_dt.strftime("%Y-%m-%d %H:%M:%S")

    resumen_ventas = conn.execute('''
        SELECT nombre_producto, tipo_mostrar, es_facturado, SUM(cantidad) as total_piezas, SUM(subtotal) as total_dinero
        FROM (
            SELECT nombre_producto, cantidad, subtotal, NULL as tipo_mostrar, facturado as es_facturado
            FROM ventas
            WHERE fecha_hora BETWEEN ? AND ? AND cancelada = 0
            UNION ALL
            SELECT
                cd.nombre_producto, cd.cantidad, cd.subtotal, NULL as tipo_mostrar,
                (SELECT facturado FROM ventas WHERE folio_venta = cd.folio_original LIMIT 1) as es_facturado
            FROM cambios_devoluciones cd
            WHERE cd.fecha_hora BETWEEN ? AND ? AND cd.tipo = 'nuevo'
            UNION ALL
            SELECT
                cd.nombre_producto, -cd.cantidad, -cd.subtotal,
                CASE WHEN EXISTS (
                    SELECT 1 FROM cambios_devoluciones cd2
                    WHERE cd2.folio_cambio = cd.folio_cambio AND cd2.tipo = 'nuevo'
                ) THEN 'cambio' ELSE 'devolucion' END as tipo_mostrar,
                (SELECT facturado FROM ventas WHERE folio_venta = cd.folio_original LIMIT 1) as es_facturado
            FROM cambios_devoluciones cd
            WHERE cd.fecha_hora BETWEEN ? AND ? AND cd.tipo = 'devuelto'
        )
        GROUP BY nombre_producto, tipo_mostrar, es_facturado
        ORDER BY total_dinero DESC
    ''', (inicio, fin, inicio, fin, inicio, fin)).fetchall()

    resumen_pago = conn.execute('''
        SELECT
            CASE WHEN metodo_pago IN ('Tarjeta de Crédito', 'Tarjeta de Débito') THEN 'Tarjeta' ELSE metodo_pago END as metodo_pago,
            SUM(subtotal) as total_dinero
        FROM (
            SELECT COALESCE(metodo_pago, 'No especificado') as metodo_pago, subtotal FROM ventas
            WHERE fecha_hora BETWEEN ? AND ? AND cancelada = 0
            UNION ALL
            SELECT metodo_pago, subtotal FROM cambios_devoluciones
            WHERE fecha_hora BETWEEN ? AND ? AND tipo = 'nuevo' AND metodo_pago IS NOT NULL
            UNION ALL
            SELECT metodo_pago, -subtotal FROM cambios_devoluciones
            WHERE fecha_hora BETWEEN ? AND ? AND tipo = 'devuelto' AND metodo_pago IS NOT NULL
        )
        GROUP BY CASE WHEN metodo_pago IN ('Tarjeta de Crédito', 'Tarjeta de Débito') THEN 'Tarjeta' ELSE metodo_pago END
    ''', (inicio, fin, inicio, fin, inicio, fin)).fetchall()

    total_semana = conn.execute('''
        SELECT
            (SELECT COALESCE(SUM(subtotal), 0) FROM ventas WHERE fecha_hora BETWEEN ? AND ? AND cancelada = 0)
            + (SELECT COALESCE(SUM(subtotal), 0) FROM cambios_devoluciones WHERE fecha_hora BETWEEN ? AND ? AND tipo = 'nuevo')
            - (SELECT COALESCE(SUM(subtotal), 0) FROM cambios_devoluciones WHERE fecha_hora BETWEEN ? AND ? AND tipo = 'devuelto')
        as gran_total
    ''', (inicio, fin, inicio, fin, inicio, fin)).fetchone()['gran_total'] or 0.0

    total_facturado = conn.execute('''
        SELECT
            (SELECT COALESCE(SUM(subtotal), 0) FROM ventas WHERE fecha_hora BETWEEN ? AND ? AND facturado = 1 AND cancelada = 0)
            - (
                SELECT COALESCE(SUM(cd.subtotal), 0)
                FROM cambios_devoluciones cd
                WHERE cd.fecha_hora BETWEEN ? AND ?
                  AND cd.tipo = 'devuelto'
                  AND (SELECT facturado FROM ventas WHERE folio_venta = cd.folio_original LIMIT 1) = 1
            )
            + (
                SELECT COALESCE(SUM(cd.subtotal), 0)
                FROM cambios_devoluciones cd
                WHERE cd.fecha_hora BETWEEN ? AND ?
                  AND cd.tipo = 'nuevo'
                  AND (SELECT facturado FROM ventas WHERE folio_venta = cd.folio_original LIMIT 1) = 1
            )
        as total
    ''', (inicio, fin, inicio, fin, inicio, fin)).fetchone()['total'] or 0.0

    return {
        "etiqueta_periodo": etiqueta_periodo,
        "resumen_ventas": resumen_ventas,
        "resumen_pago": resumen_pago,
        "total_semana": total_semana,
        "total_facturado": total_facturado,
    }

def normalizar_nombre(nombre):
    """Quita acentos, mayúsculas y símbolos para comparar nombres de forma confiable."""
    texto = nombre.lower().strip()
    texto = ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn')
    texto = re.sub(r'[^a-z0-9\s]', '', texto)
    texto = re.sub(r'\s+', ' ', texto).strip()
    return texto

def obtener_clave_orden_talla(nombre):
    """Calcula un valor de orden para que las tallas siempre queden en secuencia
    lógica (32,34,36... o XCH,CH,M,G,XL,XXL,XXXL), sin importar el orden en que
    se dieron de alta ni si se borró y volvió a crear alguna talla."""
    texto = nombre.upper().strip()

    ORDEN_TALLAS_LETRA = {
        'XCH': 0, 'XS': 0,
        'CH': 1, 'S': 1,
        'M': 2,
        'G': 3, 'L': 3,
        'XG': 4, 'XL': 4,
        'XXG': 5, 'XXL': 5,
        'XXXG': 6, 'XXXL': 6,
    }

    # Caso "TALLA 34"
    m = re.search(r'TALLA\s+(\d+)\b', texto)
    if m:
        return (1, int(m.group(1)))

    # Caso "TALLA CH" / "TALLA XL"
    m = re.search(r'TALLA\s+([A-Z]{1,4})\b', texto)
    if m and m.group(1) in ORDEN_TALLAS_LETRA:
        return (0, ORDEN_TALLAS_LETRA[m.group(1)])

    # Talla de letra suelta AL FINAL del nombre (sin la palabra "TALLA" antes).
    # IMPORTANTE: se busca solo al final (ancla $) para que abreviaturas como
    # "M/C" (Manga Corta) en medio del nombre no se confundan con la talla "M".
    for talla_letra in sorted(ORDEN_TALLAS_LETRA.keys(), key=len, reverse=True):
        if re.search(r'\b' + talla_letra + r'$', texto):
            return (0, ORDEN_TALLAS_LETRA[talla_letra])

    # Número suelto AL FINAL del nombre (sin la palabra "TALLA" antes)
    m = re.search(r'\b(\d{2,3})$', texto)
    if m:
        return (1, int(m.group(1)))

    # No se detectó talla: no se reordena, se queda al final del grupo
    return (2, 0)

def obtener_nombre_base_sin_talla(nombre):
    """Devuelve el nombre del producto sin la parte de la talla, para poder
    agrupar por coincidencia EXACTA (evita mezclar cuello redondo con polo,
    por ejemplo) y para que el orden de los grupos sea estable sin importar
    el id ni el orden en que se dieron de alta."""
    texto = normalizar_nombre(nombre)

    tallas_letra = ['xch', 'xs', 'ch', 's', 'm', 'g', 'l',
                    'xg', 'xl', 'xxg', 'xxl', 'xxxg', 'xxxl']
    # más largas primero para que "xxl" no lo capture "xl" a medias
    tallas_letra.sort(key=len, reverse=True)

    # "talla 34" / "talla ch" / "talla xl"
    texto = re.sub(r'\btalla\s+\d+\b', '', texto)
    texto = re.sub(r'\btalla\s+(?:' + '|'.join(tallas_letra) + r')\b', '', texto)

    # talla de letra suelta (sin la palabra "talla" antes)
    for t in tallas_letra:
        texto = re.sub(r'\b' + t + r'\b', '', texto)

    # número suelto de 2-3 dígitos (ej. "34" sin la palabra "talla")
    texto = re.sub(r'\b\d{2,3}\b', '', texto)

    texto = re.sub(r'\s+', ' ', texto).strip()
    return texto

def agrupar_productos_por_similitud(productos):
    """
    Reordena la lista de productos para que los que sean la MISMA prenda
    (mismo nombre base, solo cambia la talla) queden juntos y en orden de
    talla. Los grupos se ordenan alfabéticamente por su nombre base, así el
    orden es siempre estable: no depende del id ni de si se borró y se
    volvió a crear algún artículo. No modifica la base de datos, solo el
    orden en que se muestran las filas.
    """
    productos = list(productos)
    grupos = {}
    orden_grupos = []

    for p in productos:
        base = obtener_nombre_base_sin_talla(p['nombre'])
        if base not in grupos:
            grupos[base] = []
            orden_grupos.append(base)
        grupos[base].append(p)

    orden_grupos.sort()

    resultado = []
    for base in orden_grupos:
        grupo = grupos[base]
        grupo.sort(key=lambda p: obtener_clave_orden_talla(p['nombre']))
        resultado.extend(grupo)

    return resultado
def formatear_dinero_ticket(valor):
    return f"-${abs(valor):.2f}" if valor < 0 else f"${valor:.2f}"

def formatear_linea_con_precio(texto_izquierda, texto_derecha, ancho=32):
    lineas_envueltas = textwrap.wrap(texto_izquierda, width=ancho) or [""]
    resultado = ""

    for i, linea in enumerate(lineas_envueltas):
        es_ultima = (i == len(lineas_envueltas) - 1)
        if es_ultima and (len(linea) + len(texto_derecha) < ancho):
            espacios = ancho - len(linea) - len(texto_derecha)
            resultado += f"{linea}{' ' * espacios}{texto_derecha}\n"
        else:
            resultado += f"{linea}\n"
            if es_ultima:
                resultado += f"{' ' * (ancho - len(texto_derecha))}{texto_derecha}\n"

    return resultado

def generar_texto_ticket(items, total_venta, facturar, subtotal=None, iva=None, metodo_pago=None, folio=None):
    texto = "\n"
    texto += "      ARTICULOS MILITARES\n"
    texto += "            EL JOHN\n"

    if facturar:
        texto += "   --- TICKET PARA FACTURA ---\n"
    else:
        texto += "   --- COMPROBANTE DE VENTA ---\n"

    ahora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    texto += f"Fecha/Hora: {ahora}\n"
    if folio:
        texto += f"Folio: {folio}\n"
    texto += "--------------------------------\n"

    for item in items:
        linea_prod = f"{item['cantidad']}x {item['nombre']}"
        subtotal_prod = f"${(float(item['precio']) * int(item['cantidad'])):.2f}"
        texto += formatear_linea_con_precio(linea_prod, subtotal_prod, ANCHO_TICKET)

    texto += "--------------------------------\n"

    if facturar and subtotal is not None and iva is not None:
        subtotal_str = f"SUBTOTAL: ${subtotal:.2f}"
        iva_str = f"IVA (16%): ${iva:.2f}"
        texto += f"{' ' * (32 - len(subtotal_str))}{subtotal_str}\n"
        texto += f"{' ' * (32 - len(iva_str))}{iva_str}\n"

    if metodo_pago:
        pago_str = f"Metodo de Pago: {metodo_pago}"
        texto += f"{pago_str}\n"

    total_str = f"TOTAL: ${total_venta:.2f}"
    texto += f"{' ' * (32 - len(total_str))}{total_str}\n\n"

    texto += "   Gracias por su preferencia\n"
    return texto

def generar_texto_ticket_cambio(folio_cambio, folio_original, items_devueltos, items_nuevos,
                                 subtotal_devuelto, subtotal_nuevo, diferencia, metodo_pago):
    texto = "\n"
    texto += "      ARTICULOS MILITARES\n"
    texto += "            EL JOHN\n"

    if items_nuevos:
        texto += "   --- COMPROBANTE DE CAMBIO ---\n"
    else:
        texto += " --- COMPROBANTE DE DEVOLUCION ---\n"

    ahora = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    texto += f"Fecha/Hora: {ahora}\n"
    texto += f"Folio: {folio_cambio}\n"
    texto += f"Venta original: {folio_original}\n"
    texto += "--------------------------------\n"

    if items_devueltos:
        texto += "SE DEVUELVE:\n"
        for item in items_devueltos:
            linea_prod = f"{item['cantidad']}x {item['nombre']}"
            sub = f"${(float(item['precio']) * int(item['cantidad'])):.2f}"
            texto += formatear_linea_con_precio(linea_prod, sub, ANCHO_TICKET)
        dev_str = f"Total devuelto: ${subtotal_devuelto:.2f}"
        texto += f"{' ' * max(0, 32 - len(dev_str))}{dev_str}\n"

    if items_nuevos:
        texto += "--------------------------------\n"
        texto += "SE LLEVA NUEVO:\n"
        for item in items_nuevos:
            linea_prod = f"{item['cantidad']}x {item['nombre']}"
            sub = f"${(float(item['precio']) * int(item['cantidad'])):.2f}"
            texto += formatear_linea_con_precio(linea_prod, sub, ANCHO_TICKET)
        nuevo_str = f"Total nuevo: ${subtotal_nuevo:.2f}"
        texto += f"{' ' * max(0, 32 - len(nuevo_str))}{nuevo_str}\n"

    texto += "--------------------------------\n"

    if metodo_pago:
        pago_str = f"Metodo de Pago: {metodo_pago}"
        texto += f"{pago_str}\n"

    if diferencia > 0:
        dif_str = f"SE COBRO: ${diferencia:.2f}"
    elif diferencia < 0:
        dif_str = f"SE REEMBOLSO: ${abs(diferencia):.2f}"
    else:
        dif_str = "SIN DIFERENCIA DE DINERO"
    texto += f"{' ' * max(0, 32 - len(dif_str))}{dif_str}\n\n"

    texto += "   Gracias por su preferencia\n"
    return texto

def _enviar_raw_a_impresora(texto):
    """Manda el texto directo a la impresora térmica vía el spooler de Windows, en formato RAW/ESC-POS."""
    datos = ESC_INIT + ESC_CODEPAGE_PC437 + texto.encode('cp437', errors='replace') + b'\n' + GS_CORTE_PARCIAL

    hPrinter = win32print.OpenPrinter(NOMBRE_IMPRESORA_TICKETS)
    try:
        hJob = win32print.StartDocPrinter(hPrinter, 1, ("Ticket El John", None, "RAW"))
        try:
            win32print.StartPagePrinter(hPrinter)
            win32print.WritePrinter(hPrinter, datos)
            win32print.EndPagePrinter(hPrinter)
        finally:
            win32print.EndDocPrinter(hPrinter)
    finally:
        win32print.ClosePrinter(hPrinter)

def imprimir_ticket(texto, ruta_backup=None):
    if ruta_backup is None:
        ruta_backup = ARCHIVO_SIMULADOR_TICKETS

    try:
        with open(ruta_backup, "w", encoding="utf-8") as f:
            f.write(texto)
    except Exception as e:
        print(f"⚠️ No se pudo guardar copia de respaldo del ticket: {e}")

    try:
        _enviar_raw_a_impresora(texto)
        return True
    except Exception as e:
        print(f"⚠️ No se pudo imprimir en '{NOMBRE_IMPRESORA_TICKETS}': {e}")
        path_absoluto = os.path.abspath(ruta_backup)
        webbrowser.open(f"file://{path_absoluto}")
        return False

@app.route('/')
def index():
    conn = get_db_connection()
    productos = conn.execute("SELECT id, codigo_barras, nombre, cantidad, precio FROM productos ORDER BY id DESC").fetchall()
    productos = agrupar_productos_por_similitud(productos)
    conn.close()
    return render_template('index.html', productos=productos)

@app.route('/agregar', methods=['POST'])
def agregar():
    codigo = request.form.get('codigo_barras', '').strip()
    nombre = request.form['nombre'].strip()
    cantidad = int(request.form['cantidad'])
    precio = float(request.form.get('precio', 0.0))
    forzar = request.form.get('forzar', '0') == '1'
    forzar_codigo = request.form.get('forzar_codigo', '0') == '1'

    if precio <= 0:
        return jsonify({"success": False, "error": "El precio debe ser un número mayor a 0"}), 400
    if codigo and not codigo.isdigit():
        return jsonify({"success": False, "error": "El código de barras debe contener únicamente números"}), 400

    conn = get_db_connection()

    if not forzar:
        nombre_norm = normalizar_nombre(nombre)
        existentes = conn.execute("SELECT codigo_barras, nombre FROM productos").fetchall()
        for e in existentes:
            if normalizar_nombre(e['nombre']) == nombre_norm and e['codigo_barras'] != codigo:
                conn.close()
                return jsonify({
                    "success": False,
                    "tipo": "duplicado_nombre",
                    "error": f"Ya existe un artículo llamado '{e['nombre']}' con código {e['codigo_barras']}"
                }), 409
    if codigo and not forzar_codigo:
        existente_por_codigo = conn.execute(
            "SELECT nombre FROM productos WHERE codigo_barras = ?", (codigo,)
        ).fetchone()
        if existente_por_codigo and normalizar_nombre(existente_por_codigo['nombre']) != normalizar_nombre(nombre):
            conn.close()
            return jsonify({
                "success": False,
                "tipo": "duplicado_codigo",
                "error": f"El código {codigo} ya pertenece a '{existente_por_codigo['nombre']}'. Si continúas, ese artículo se sobrescribirá con los datos nuevos."
            }), 409
    if not codigo:
        codigo = str(obtener_siguiente_codigo_auto(conn))
        guardar_siguiente_codigo_auto(conn, int(codigo) + 1)

    try:
        conn.execute("INSERT INTO productos (codigo_barras, nombre, cantidad, precio) VALUES (?, ?, ?, ?)",
                     (codigo, nombre, cantidad, precio))
    except sqlite3.IntegrityError:
        conn.execute("UPDATE productos SET cantidad = cantidad + ?, nombre = ?, precio = ? WHERE codigo_barras = ?",
                     (cantidad, nombre, precio, codigo))
    conn.commit()

    producto = conn.execute("SELECT * FROM productos WHERE codigo_barras = ?", (codigo,)).fetchone()
    conn.close()

    return jsonify({
        "success": True,
        "producto": {
            "id": producto['id'],
            "codigo_barras": producto['codigo_barras'],
            "nombre": producto['nombre'],
            "cantidad": producto['cantidad'],
            "precio": producto['precio']
        }
    })

@app.route('/api/editar_producto', methods=['POST'])
def api_editar_producto():
    datos = request.get_json()
    p_id = datos.get('id')
    codigo = str(datos.get('codigo_barras', '')).strip()
    nombre = str(datos.get('nombre', '')).strip()
    precio = float(datos.get('precio', 0))
    cantidad = datos.get('cantidad', None)

    if not nombre:
        return jsonify({"success": False, "error": "El nombre no puede estar vacío"}), 400
    if precio <= 0:
        return jsonify({"success": False, "error": "El precio debe ser mayor a 0"}), 400
    if codigo and not codigo.isdigit():
        return jsonify({"success": False, "error": "El código de barras debe contener únicamente números"}), 400

    if cantidad is not None:
        try:
            cantidad = int(cantidad)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "La cantidad debe ser un número entero"}), 400
        if cantidad < 0:
            return jsonify({"success": False, "error": "La cantidad no puede ser negativa"}), 400

    conn = get_db_connection()

    if codigo:
        duplicado = conn.execute(
            "SELECT id FROM productos WHERE codigo_barras = ? AND id <> ?",
            (codigo, p_id)
        ).fetchone()
        if duplicado:
            conn.close()
            return jsonify({"success": False, "error": "Ese código de barras ya está en uso por otro artículo"}), 400

    nombre_norm = normalizar_nombre(nombre)
    otros = conn.execute("SELECT id, nombre FROM productos WHERE id <> ?", (p_id,)).fetchall()
    for o in otros:
        if normalizar_nombre(o['nombre']) == nombre_norm:
            conn.close()
            return jsonify({"success": False, "error": f"Ya existe otro artículo llamado '{o['nombre']}'"}), 400

    if cantidad is not None:
        conn.execute(
            "UPDATE productos SET codigo_barras = ?, nombre = ?, precio = ?, cantidad = ? WHERE id = ?",
            (codigo, nombre, precio, cantidad, p_id)
        )
    else:
        conn.execute(
            "UPDATE productos SET codigo_barras = ?, nombre = ?, precio = ? WHERE id = ?",
            (codigo, nombre, precio, p_id)
        )
    conn.commit()
    conn.close()
    return jsonify({"success": True})

@app.route('/eliminar/<int:id>', methods=['POST'])
def eliminar(id):
    conn = get_db_connection()
    conn.execute("DELETE FROM productos WHERE id = ?", (id,))
    conn.commit()
    conn.close()
    return redirect(url_for('index'))

@app.route('/api/buscar/<codigo>')
def api_buscar(codigo):
    conn = get_db_connection()
    p = conn.execute("SELECT * FROM productos WHERE codigo_barras = ?", (codigo.strip(),)).fetchone()
    conn.close()
    if p:
        return jsonify({"encontrado": True, "id": p['id'], "nombre": p['nombre'], "precio": p['precio'], "stock": p['cantidad']})
    return jsonify({"encontrado": False}), 404

@app.route('/api/vender', methods=['POST'])
def api_vender():
    datos = request.get_json()
    items = datos.get('items', [])
    requiere_factura = 1 if datos.get('facturar') else 0
    metodo_pago = datos.get('metodo_pago', 'No especificado')
    fecha_actual = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()
    try:
        folio = generar_folio(conn, requiere_factura == 1)
        total_venta = 0.0
        for item in items:
            cursor = conn.execute("UPDATE productos SET cantidad = cantidad - ? WHERE id = ? AND cantidad >= ?",
                         (item['cantidad'], item['id'], item['cantidad']))

            if cursor.rowcount == 0:
                # No había stock suficiente en este instante: se cancela toda la venta
                # para que el inventario y el dinero cobrado nunca queden desincronizados.
                conn.rollback()
                return jsonify({
                    "success": False,
                    "error": f"Stock insuficiente para \"{item['nombre']}\". Actualiza la página e intenta de nuevo."
                }), 409

            subtotal = float(item['precio']) * int(item['cantidad'])
            total_venta += subtotal
            conn.execute('''
                INSERT INTO ventas (producto_id, nombre_producto, cantidad, precio_unitario, subtotal, fecha_hora, facturado, metodo_pago, folio_venta)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (item['id'], item['nombre'], item['cantidad'], item['precio'], subtotal, fecha_actual, requiere_factura, metodo_pago, folio))

        conn.commit()

        if requiere_factura == 1:
            iva = total_venta * 0.16
            total_ticket = total_venta + iva
        else:
            iva = 0.0
            total_ticket = total_venta

        texto_ticket = generar_texto_ticket(items, total_ticket, facturar=(requiere_factura == 1), subtotal=total_venta, iva=iva, metodo_pago=metodo_pago, folio=folio)
        imprimir_ticket(texto_ticket)  # primera copia; la segunda (si aplica) la pide el frontend

        return jsonify({"success": True, "folio": folio})
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        conn.close()

@app.route('/api/reimprimir_ultimo', methods=['POST'])
def api_reimprimir_ultimo():
    if not os.path.exists(ARCHIVO_SIMULADOR_TICKETS):
        return jsonify({"success": False, "error": "No hay ningún ticket registrado aún."}), 404

    with open(ARCHIVO_SIMULADOR_TICKETS, "r", encoding="utf-8") as f:
        texto = f.read()

    imprimir_ticket(texto)
    return jsonify({"success": True})

@app.route('/api/cancelar_venta', methods=['POST'])
def api_cancelar_venta():
    datos = request.get_json()
    folio = str(datos.get('folio', '')).strip()

    if not folio:
        return jsonify({"success": False, "error": "Falta el folio de la venta a cancelar."}), 400

    conn = get_db_connection()
    try:
        items = conn.execute('''
            SELECT producto_id, nombre_producto, cantidad, subtotal, fecha_hora
            FROM ventas
            WHERE folio_venta = ? AND cancelada = 0
        ''', (folio,)).fetchall()

        if not items:
            conn.close()
            return jsonify({"success": False, "error": "Esa venta ya fue cancelada o no existe."}), 404

        # Solo se permite cancelar ventas MUY recientes (evita anular ventas viejas
        # por error). Para corregir una venta pasada está "Cambios y Devoluciones",
        # que sí queda registrado como movimiento en el historial.
        fecha_venta = datetime.datetime.strptime(items[0]['fecha_hora'], "%Y-%m-%d %H:%M:%S")
        minutos_transcurridos = (datetime.datetime.now() - fecha_venta).total_seconds() / 60
        if minutos_transcurridos > 15:
            conn.close()
            return jsonify({
                "success": False,
                "error": "Esta venta tiene más de 15 minutos. Usa 'Cambios y Devoluciones' para corregirla."
            }), 400

        # Si ya se hizo un cambio/devolución sobre este folio, no se puede cancelar
        # de golpe: podría descuadrar el inventario o el dinero ya ajustado.
        tiene_cambios = conn.execute('''
            SELECT 1 FROM cambios_devoluciones WHERE folio_original = ? LIMIT 1
        ''', (folio,)).fetchone()
        if tiene_cambios:
            conn.close()
            return jsonify({
                "success": False,
                "error": "Esta venta ya tiene un cambio o devolución registrado. Usa 'Cambios y Devoluciones' en vez de cancelar."
            }), 400

        for item in items:
            conn.execute("UPDATE productos SET cantidad = cantidad + ? WHERE id = ?",
                         (item['cantidad'], item['producto_id']))

        conn.execute("UPDATE ventas SET cancelada = 1 WHERE folio_venta = ?", (folio,))
        conn.commit()
        conn.close()

        total_cancelado = sum(i['subtotal'] for i in items)
        return jsonify({
            "success": True,
            "folio": folio,
            "total": total_cancelado,
            "items": [{"id": i['producto_id'], "cantidad": i['cantidad'], "nombre": i['nombre_producto']} for i in items]
        })
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/buscar_ventas_cambio')
def api_buscar_ventas_cambio():
    """Busca folios de venta para hacer un cambio/devolución, dentro de la
    semana indicada por 'offset' (igual que el Historial Semanal). El folio
    es un filtro adicional opcional."""
    folio_texto = request.args.get('folio', '').strip().upper()
    offset = int(request.args.get('offset', 0) or 0)

    inicio_dt, fin_dt = obtener_rango_semanal(offset)
    etiqueta_periodo = etiqueta_semana(inicio_dt, fin_dt)
    inicio = inicio_dt.strftime("%Y-%m-%d %H:%M:%S")
    fin = fin_dt.strftime("%Y-%m-%d %H:%M:%S")

    condiciones = ["folio_venta IS NOT NULL", "cancelada = 0", "fecha_hora BETWEEN ? AND ?"]
    parametros = [inicio, fin]

    if folio_texto:
        condiciones.append("folio_venta LIKE ?")
        parametros.append(f"%{folio_texto}%")

    where_sql = " AND ".join(condiciones)

    conn = get_db_connection()
    filas = conn.execute(f'''
        SELECT folio_venta, MIN(fecha_hora) as fecha_hora,
               GROUP_CONCAT(cantidad || 'x ' || nombre_producto, ', ') as articulos,
               SUM(subtotal) as total
        FROM ventas
        WHERE {where_sql}
        GROUP BY folio_venta
        ORDER BY fecha_hora DESC
        LIMIT 50
    ''', parametros).fetchall()
    conn.close()

    return jsonify({
        "etiqueta_periodo": etiqueta_periodo,
        "ventas": [dict(f) for f in filas]
    })

@app.route('/api/detalle_venta_cambio/<folio>')
def api_detalle_venta_cambio(folio):
    """Artículos de un folio con cuánto ya se devolvió y cuánto queda disponible
    para devolver (por si ya hubo una devolución parcial antes)."""
    conn = get_db_connection()
    items = conn.execute('''
        SELECT producto_id, nombre_producto, precio_unitario, SUM(cantidad) as cantidad_vendida
        FROM ventas
        WHERE folio_venta = ? AND cancelada = 0
        GROUP BY producto_id, nombre_producto, precio_unitario
    ''', (folio,)).fetchall()

    resultado = []
    for item in items:
        ya_devuelto = conn.execute('''
            SELECT COALESCE(SUM(cantidad), 0) as total FROM cambios_devoluciones
            WHERE folio_original = ? AND producto_id = ? AND tipo = 'devuelto'
        ''', (folio, item['producto_id'])).fetchone()['total']

        resultado.append({
            "producto_id": item['producto_id'],
            "nombre_producto": item['nombre_producto'],
            "precio_unitario": item['precio_unitario'],
            "cantidad_vendida": item['cantidad_vendida'],
            "ya_devuelto": ya_devuelto,
            "disponible_para_devolver": max(0, item['cantidad_vendida'] - ya_devuelto)
        })

    conn.close()
    return jsonify(resultado)

@app.route('/api/procesar_cambio', methods=['POST'])
def api_procesar_cambio():
    datos = request.get_json()
    folio_original = str(datos.get('folio_original', '')).strip()
    items_devueltos = datos.get('items_devueltos', [])
    items_nuevos = datos.get('items_nuevos', [])
    metodo_pago = datos.get('metodo_pago')

    if not folio_original:
        return jsonify({"success": False, "error": "Falta el folio de la venta original."}), 400
    if not items_devueltos:
        return jsonify({"success": False, "error": "Selecciona al menos un artículo a devolver."}), 400

    conn = get_db_connection()
    try:
        # Revalidar disponibilidad en el servidor (por si dos cajeros lo hacen a la vez)
        for item in items_devueltos:
            vendido = conn.execute('''
                SELECT COALESCE(SUM(cantidad), 0) as total FROM ventas
                WHERE folio_venta = ? AND producto_id = ?
            ''', (folio_original, item['id'])).fetchone()['total']
            ya_devuelto = conn.execute('''
                SELECT COALESCE(SUM(cantidad), 0) as total FROM cambios_devoluciones
                WHERE folio_original = ? AND producto_id = ? AND tipo = 'devuelto'
            ''', (folio_original, item['id'])).fetchone()['total']
            disponible = vendido - ya_devuelto
            if item['cantidad'] > disponible:
                conn.close()
                return jsonify({
                    "success": False,
                    "error": f"Solo hay {disponible} pieza(s) disponible(s) para devolver de \"{item['nombre']}\"."
                }), 409

        subtotal_devuelto = sum(float(i['precio']) * int(i['cantidad']) for i in items_devueltos)
        subtotal_nuevo = sum(float(i['precio']) * int(i['cantidad']) for i in items_nuevos)
        diferencia = subtotal_nuevo - subtotal_devuelto

        if diferencia != 0 and not metodo_pago:
            conn.close()
            return jsonify({"success": False, "error": "Falta el método de pago para la diferencia."}), 400

        folio_cambio = generar_folio_cambio(conn)
        fecha_actual = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        metodo_pago_guardado = metodo_pago if diferencia != 0 else None
        productos_recreados = []

        for item in items_devueltos:
            # Si el producto ya no existe en el catálogo (fue eliminado después de
            # la venta original), el UPDATE de abajo no afectaría ninguna fila y la
            # pieza física que el cliente trae de vuelta jamás se reflejaría en el
            # stock. Para evitar que el inventario quede desincronizado en
            # silencio, se recrea el artículo con el mismo id (SQLite AUTOINCREMENT
            # nunca reutiliza un id ya usado, así que no hay riesgo de choque con
            # un producto nuevo) y se le asigna un código de barras automático,
            # ya que el código original no se conserva una vez borrado.
            existe = conn.execute("SELECT id FROM productos WHERE id = ?", (item['id'],)).fetchone()
            if not existe:
                codigo_recreado = str(obtener_siguiente_codigo_auto(conn))
                guardar_siguiente_codigo_auto(conn, int(codigo_recreado) + 1)
                conn.execute(
                    "INSERT INTO productos (id, codigo_barras, nombre, cantidad, precio) VALUES (?, ?, ?, 0, ?)",
                    (item['id'], codigo_recreado, item['nombre'], item['precio'])
                )
                productos_recreados.append({"nombre": item['nombre'], "codigo_nuevo": codigo_recreado})

            conn.execute("UPDATE productos SET cantidad = cantidad + ? WHERE id = ?",
                         (item['cantidad'], item['id']))
            conn.execute('''
                INSERT INTO cambios_devoluciones
                (folio_cambio, folio_original, tipo, producto_id, nombre_producto, cantidad, precio_unitario, subtotal, fecha_hora, metodo_pago)
                VALUES (?, ?, 'devuelto', ?, ?, ?, ?, ?, ?, ?)
            ''', (folio_cambio, folio_original, item['id'], item['nombre'], item['cantidad'],
                  item['precio'], float(item['precio']) * int(item['cantidad']), fecha_actual, metodo_pago_guardado))

        for item in items_nuevos:
            cursor = conn.execute("UPDATE productos SET cantidad = cantidad - ? WHERE id = ? AND cantidad >= ?",
                                   (item['cantidad'], item['id'], item['cantidad']))
            if cursor.rowcount == 0:
                conn.rollback()
                return jsonify({
                    "success": False,
                    "error": f"Stock insuficiente para \"{item['nombre']}\". Actualiza la página e intenta de nuevo."
                }), 409
            conn.execute('''
                INSERT INTO cambios_devoluciones
                (folio_cambio, folio_original, tipo, producto_id, nombre_producto, cantidad, precio_unitario, subtotal, fecha_hora, metodo_pago)
                VALUES (?, ?, 'nuevo', ?, ?, ?, ?, ?, ?, ?)
            ''', (folio_cambio, folio_original, item['id'], item['nombre'], item['cantidad'],
                  item['precio'], float(item['precio']) * int(item['cantidad']), fecha_actual, metodo_pago_guardado))

        conn.commit()

        texto_ticket = generar_texto_ticket_cambio(
            folio_cambio, folio_original, items_devueltos, items_nuevos,
            subtotal_devuelto, subtotal_nuevo, diferencia, metodo_pago_guardado
        )
        imprimir_ticket(texto_ticket)

        return jsonify({
            "success": True,
            "folio_cambio": folio_cambio,
            "diferencia": diferencia,
            "productos_recreados": productos_recreados
        })
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        conn.close()

@app.route('/api/historial_cambios')
def api_historial_cambios():
    """Historial visible de cambios/devoluciones, agrupado por folio_cambio,
    con navegación semanal igual que el Historial Semanal de ventas."""
    offset = int(request.args.get('offset', 0) or 0)
    inicio_dt, fin_dt = obtener_rango_semanal(offset)
    etiqueta_periodo = etiqueta_semana(inicio_dt, fin_dt)
    inicio = inicio_dt.strftime("%Y-%m-%d %H:%M:%S")
    fin = fin_dt.strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db_connection()

    filas = conn.execute('''
        SELECT
            folio_cambio,
            folio_original,
            MIN(fecha_hora) as fecha_hora,
            MAX(metodo_pago) as metodo_pago,
            GROUP_CONCAT(CASE WHEN tipo = 'devuelto' THEN cantidad || 'x ' || nombre_producto END, ', ') as items_devueltos,
            GROUP_CONCAT(CASE WHEN tipo = 'nuevo' THEN cantidad || 'x ' || nombre_producto END, ', ') as items_nuevos,
            SUM(CASE WHEN tipo = 'devuelto' THEN subtotal ELSE 0 END) as total_devuelto,
            SUM(CASE WHEN tipo = 'nuevo' THEN subtotal ELSE 0 END) as total_nuevo
        FROM cambios_devoluciones
        WHERE fecha_hora BETWEEN ? AND ?
        GROUP BY folio_cambio, folio_original
        ORDER BY fecha_hora DESC
    ''', (inicio, fin)).fetchall()

    operaciones = []
    total_devuelto_semana = 0.0
    total_nuevo_semana = 0.0

    for f in filas:
        total_devuelto_semana += f['total_devuelto'] or 0
        total_nuevo_semana += f['total_nuevo'] or 0
        operaciones.append({
            "folio_cambio": f['folio_cambio'],
            "folio_original": f['folio_original'],
            "fecha_hora": f['fecha_hora'],
            "metodo_pago": f['metodo_pago'],
            "items_devueltos": f['items_devueltos'] or '—',
            "items_nuevos": f['items_nuevos'] or '—',
            "total_devuelto": f['total_devuelto'] or 0,
            "total_nuevo": f['total_nuevo'] or 0,
            "diferencia": (f['total_nuevo'] or 0) - (f['total_devuelto'] or 0),
            "tipo": "Cambio" if f['items_nuevos'] else "Devolución"
        })

    conn.close()

    return jsonify({
        "etiqueta_periodo": etiqueta_periodo,
        "operaciones": operaciones,
        "total_devuelto_semana": total_devuelto_semana,
        "total_nuevo_semana": total_nuevo_semana,
        "diferencia_neta_semana": total_nuevo_semana - total_devuelto_semana,
        "cantidad_operaciones": len(operaciones)
    })

@app.route('/api/resumen_semanal')
def api_resumen_semanal():
    offset = int(request.args.get('offset', 0) or 0)
    conn = get_db_connection()
    resumen = calcular_resumen_semanal(conn, offset)
    conn.close()

    return jsonify({
        "etiqueta_periodo": resumen['etiqueta_periodo'],
        "total_semana": resumen['total_semana'],
        "total_facturado": resumen['total_facturado'],
        "resumen_ventas": [dict(r) for r in resumen['resumen_ventas']],
        "resumen_pago": [dict(r) for r in resumen['resumen_pago']]
    })

@app.route('/api/imprimir_resumen_ticket', methods=['POST'])
def api_imprimir_resumen_ticket():
    # El ticket de resumen SIEMPRE es semanal, sin importar si en pantalla
    # se está viendo "Mes": así el cajero siempre sabe qué va a salir impreso.
    datos = request.get_json(silent=True) or {}
    offset = int(datos.get('offset', 0) or 0)

    conn = get_db_connection()
    resumen = calcular_resumen_semanal(conn, offset)

    inicio_dt, fin_dt = obtener_rango_semanal(offset)
    inicio = inicio_dt.strftime("%Y-%m-%d %H:%M:%S")
    fin = fin_dt.strftime("%Y-%m-%d %H:%M:%S")

    etiqueta = resumen['etiqueta_periodo']
    resumen_ventas = resumen['resumen_ventas']
    resumen_pago = resumen['resumen_pago']
    total_semana = resumen['total_semana']
    total_facturado = resumen['total_facturado']

    texto = "\n      ARTICULOS MILITARES\n"
    texto += "            EL JOHN\n"
    texto += "  === RESUMEN DE VENTAS ===\n"
    for linea in textwrap.wrap(etiqueta, width=ANCHO_TICKET):
        texto += f"{linea}\n"
    texto += "--------------------------------\n"

    def _linea_etiqueta(etiqueta, valor, ancho=32):
        texto_completo = f"{etiqueta}{valor}"
        return textwrap.fill(texto_completo, width=ancho, subsequent_indent=" " * len(etiqueta)) + "\n"

    def _linea_venta(r):
        linea = f"{r['total_piezas']}u {r['nombre_producto']}"
        dinero = formatear_dinero_ticket(r['total_dinero'])
        return formatear_linea_con_precio(linea, dinero, ANCHO_TICKET)

    # Se excluyen los renglones de tipo 'cambio'/'devolucion': esa información
    # ya se muestra completa y clara en la sección "CAMBIOS DE LA SEMANA",
    # para no repetirla de forma suelta y confusa aquí arriba.
    ventas_normales = [r for r in resumen_ventas if r['es_facturado'] != 1 and r['tipo_mostrar'] is None]
    ventas_facturadas = [r for r in resumen_ventas if r['es_facturado'] == 1 and r['tipo_mostrar'] is None]

    filas_cambios = conn.execute('''
        SELECT
            folio_cambio,
            folio_original,
            MIN(fecha_hora) as fecha_hora,
            GROUP_CONCAT(CASE WHEN tipo = 'devuelto' THEN cantidad || 'x ' || nombre_producto END, ', ') as items_devueltos,
            GROUP_CONCAT(CASE WHEN tipo = 'nuevo' THEN cantidad || 'x ' || nombre_producto END, ', ') as items_nuevos,
            SUM(CASE WHEN tipo = 'devuelto' THEN subtotal ELSE 0 END) as total_devuelto,
            SUM(CASE WHEN tipo = 'nuevo' THEN subtotal ELSE 0 END) as total_nuevo
        FROM cambios_devoluciones
        WHERE fecha_hora BETWEEN ? AND ?
        GROUP BY folio_cambio, folio_original
        ORDER BY fecha_hora ASC
    ''', (inicio, fin)).fetchall()

    conn.close()

    texto += "        VENTA NORMAL\n"
    texto += "--------------------------------\n"
    if ventas_normales:
        for r in ventas_normales:
            texto += _linea_venta(r)
    else:
        texto += "     Sin movimientos\n"

    texto += "--------------------------------\n"
    texto += "          FACTURADO\n"
    texto += "--------------------------------\n"
    if ventas_facturadas:
        for r in ventas_facturadas:
            texto += _linea_venta(r)
    else:
        texto += "     Sin movimientos\n"

    texto += "--------------------------------\n"
    texto += "     CAMBIOS DE LA SEMANA\n"
    texto += "--------------------------------\n"
    if filas_cambios:
        for fc in filas_cambios:
            tipo_op = "CAMBIO" if fc['items_nuevos'] else "DEVOLUCION"
            texto += f"{fc['folio_cambio']}  ({tipo_op})\n"
            texto += f"Venta original: {fc['folio_original']}\n"
            texto += _linea_etiqueta("Devolvio: ", fc['items_devueltos'] or '-')
            if fc['items_nuevos']:
                texto += _linea_etiqueta("Se llevo: ", fc['items_nuevos'])
            diferencia = (fc['total_nuevo'] or 0) - (fc['total_devuelto'] or 0)
            if diferencia > 0:
                texto += f"Se cobro diferencia: ${diferencia:.2f}\n"
            elif diferencia < 0:
                texto += f"Se reembolso: ${abs(diferencia):.2f}\n"
            else:
                texto += "Sin diferencia de dinero\n"
            texto += "--------------------------------\n"
    else:
        texto += "   Sin cambios ni devoluciones\n"
        texto += "--------------------------------\n"

    texto += "     DESGLOSE POR PAGO\n"
    texto += "--------------------------------\n"

    for m in resumen_pago:
        texto += formatear_linea_con_precio(m['metodo_pago'], f"${m['total_dinero']:.2f}", ANCHO_TICKET)

    texto += "--------------------------------\n"
    facturado_str = f"TOTAL FACTURADO: ${total_facturado:.2f}"
    texto += f"{' ' * max(0, 32 - len(facturado_str))}{facturado_str}\n"
    gran_total_str = f"RECAUDADO: ${total_semana:.2f}"
    texto += f"{' ' * max(0, 32 - len(gran_total_str))}{gran_total_str}\n"

    imprimir_ticket(texto, ARCHIVO_SIMULADOR_RESUMEN)
    return jsonify({"success": True})

def matar_proceso():
    time.sleep(1.0)
    os._exit(0)

@app.route('/apagar')
def app_shutdown():
    """Muestra una página de apagado estilizada y luego cierra el servidor."""
    threading.Timer(1.0, matar_proceso).start()
    return '''
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Apagando sistema...</title>
        <link href="https://fonts.googleapis.com/css2?family=Rajdhani:wght@600;700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
        <style>
            :root {
                --bg-principal: #0d1114;
                --verde-oliva: #4B5320;
                --dorado: #C5A44A;
                --borde: #2b2b1a;
                --glow-dorado: 0 0 20px rgba(197, 164, 74, 0.5);
            }
            * { margin: 0; padding: 0; box-sizing: border-box; }
            body {
                background-color: var(--bg-principal);
                background-image: radial-gradient(circle at 20% 50%, rgba(75, 83, 32, 0.15), transparent 60%);
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                font-family: 'Inter', sans-serif;
            }
            .shutdown-card {
                background: linear-gradient(145deg, #1a1e13 0%, #11140c 100%);
                border: 1px solid var(--borde);
                border-top: 4px solid var(--verde-oliva);
                border-radius: 12px;
                padding: 3rem 2.5rem;
                max-width: 480px;
                width: 90%;
                text-align: center;
                box-shadow: 0 20px 40px rgba(0,0,0,0.7), var(--glow-dorado);
            }
            .logo-text {
                font-family: 'Rajdhani', sans-serif;
                font-size: 2.4rem;
                font-weight: 700;
                letter-spacing: 2px;
                color: #e0e0d0;
                margin-bottom: 0.5rem;
            }
            .logo-text span {
                color: var(--dorado);
                text-shadow: var(--glow-dorado);
            }
            .tagline {
                font-size: 0.85rem;
                text-transform: uppercase;
                letter-spacing: 3px;
                color: #7a7a5c;
                margin-bottom: 2rem;
            }
            .icono-apagado {
                font-size: 4rem;
                margin-bottom: 1.5rem;
            }
            .mensaje-apagado {
                font-size: 1.4rem;
                font-weight: 600;
                color: #dcdcc0;
                margin-bottom: 0.5rem;
            }
            .instruccion {
                font-size: 0.95rem;
                color: #6b6b4a;
            }
            hr {
                border: none;
                border-top: 1px solid var(--borde);
                margin: 1.5rem 0;
            }
        </style>
    </head>
    <body>
        <div class="shutdown-card">
            <div class="logo-text">ARTÍCULOS MILITARES <span>EL JOHN</span></div>
            <div class="tagline">Sistema de Punto de Venta</div>
            <div class="icono-apagado">🔒</div>
            <div class="mensaje-apagado">SISTEMA APAGADO</div>
            <div class="instruccion">El servidor se ha detenido correctamente.</div>
            <hr>
            <div class="instruccion">Puede cerrar esta ventana.</div>
        </div>
    </body>
    </html>
    '''

def abrir_navegador():
    url = "http://127.0.0.1:8080/"

    while True:
        try:
            urllib.request.urlopen(url)
            break
        except:
            time.sleep(0.5)

    webbrowser.open(url)

def evitar_multiples_instancias():
    if sys.platform == "win32":
        APP_MUTEX = "ArticulosMilitaresElJohn"
        mutex = ctypes.windll.kernel32.CreateMutexW(None, False, APP_MUTEX)
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            webbrowser.open("http://127.0.0.1:8080")
            sys.exit()

if __name__ == '__main__':
    evitar_multiples_instancias()
    respaldar_base_de_datos()
    init_db()
    threading.Thread(target=abrir_navegador).start()
    app.run(host='0.0.0.0', port=8080, use_reloader=False)
