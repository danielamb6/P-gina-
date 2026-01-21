from flask import Flask, request, jsonify
from flask_cors import CORS
import psycopg2
from psycopg2.extras import RealDictCursor
import datetime

app = Flask(__name__)
CORS(app)

# CONEXIÓN A BD
DB_URI = 'postgresql://neondb_owner:npg_LOQTwP86bvYc@ep-floral-meadow-ahobjrmx-pooler.c-3.us-east-1.aws.neon.tech/neondb?sslmode=require'

def get_db_connection():
    try:
        conn = psycopg2.connect(DB_URI)
        return conn
    except Exception as e:
        print(f"❌ Error de conexión: {e}")
        return None

# --- RUTA TICKETS (GET) ---
@app.route('/api/tickets', methods=['GET'])
def obtener_tickets():
    conn = get_db_connection()
    if not conn: return jsonify([])
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # JOIN para traer nombres reales
        query = """
            SELECT 
                t.id, t.num_autobus, t.estado, t.fecha_creacion,
                CONCAT(c.nombre, ' ', c.primer_apellido) as cliente,
                e.empresa,
                fr.falla as falla_descripcion,
                CONCAT(tec.nombre, ' ', tec.primer_apellido) as tecnico_nombre
            FROM tickets t
            LEFT JOIN cliente c ON t.id_clientes = c.id
            LEFT JOIN empresas e ON c.id_empresa = e.id
            LEFT JOIN falla_reportada fr ON t.id_falla_reportada = fr.id
            LEFT JOIN fichas_tecnicas ft ON t.id = ft.id_ticket
            LEFT JOIN tecnicos tec ON ft.id_tecnico = tec.id
            ORDER BY t.id DESC
        """
        cur.execute(query)
        data = cur.fetchall()
        # Formatear fechas para JSON
        for item in data:
            if item['fecha_creacion']:
                item['fecha_creacion'] = item['fecha_creacion'].strftime('%Y-%m-%d')
        return jsonify(data)
    except Exception as e:
        print(f"Error obteniendo tickets: {e}")
        return jsonify([])
    finally:
        if conn: conn.close()

# --- RUTA CAMBIAR ESTADO TICKET (PUT) ---
@app.route('/api/tickets/<int:id_ticket>/estado', methods=['PUT'])
def actualizar_estado_ticket(id_ticket):
    data = request.json
    nuevo_estado = data.get('estado')
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE tickets SET estado = %s WHERE id = %s", (nuevo_estado, id_ticket))
        conn.commit()
        return jsonify({"message": "Estado actualizado"}), 200
    except Exception as e:
        print(f"Error actualizando estado: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn: conn.close()

# --- RUTA CAMBIAR ACTIVO/INACTIVO (Para Técnicos y Clientes) ---
@app.route('/api/<tipo>/<int:id>/toggle', methods=['PUT'])
def toggle_activo(tipo, id):
    # Definimos la tabla correcta según el parámetro de la URL
    tabla = 'tecnicos' if tipo == 'tecnicos' else 'cliente'
    
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        # Invierte el valor booleano actual (True -> False, False -> True)
        cur.execute(f"UPDATE {tabla} SET activo = NOT activo WHERE id = %s", (id,))
        conn.commit()
        return jsonify({"message": "Estado cambiado"}), 200
    except Exception as e:
        print(f"Error cambiando estado {tipo}: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn: conn.close()

# --- RUTA CATALOGOS (CORREGIDA PARA DETALLE Y SOLUCION) ---
@app.route('/api/catalogos/<tabla>', methods=['GET', 'POST'])
def gestionar_catalogos(tabla):
    conn = get_db_connection()
    if not conn: return jsonify({"error": "Error de conexión"}), 500
    
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    # MAPEO EXACTO SEGÚN TU EXCEL - CONEXIÓN CORRECTA
    mapa_tablas = {
        'equipo': 'equipo',
        'cat_elementos': 'elemento',
        'falla_reportada': 'falla',
        'accesorios': 'accesorios',
        'solucion': 'solucion',  # Tabla: solución, columna: solucion
        'detalle_revision': 'detalle_revision',  # Tabla: descripción, columna: descripción
        'empresas': 'empresa'
    }
    
    # Verificar tabla válida
    if tabla not in mapa_tablas:
        return jsonify({"error": "Tabla no válida"}), 400
        
    columna = mapa_tablas[tabla]

    try:
        if request.method == 'GET':
            # Obtener todos los registros
            if tabla == 'solucion':
                # Para tabla solución
                cur.execute(f"SELECT id, solucion as descripcion FROM solución ORDER BY id DESC")
            elif tabla == 'detalle_revision':
                # Para tabla descripción (detalle_revision)
                cur.execute(f"SELECT id, descripción as descripcion FROM descripción ORDER BY id DESC")
            else:
                # Para otras tablas
                cur.execute(f"SELECT id, {columna} as descripcion FROM {tabla} ORDER BY id DESC")
            
            data = cur.fetchall()
            return jsonify(data)
            
        elif request.method == 'POST':
            valor = request.json.get('valor')
            if not valor:
                return jsonify({"error": "Valor requerido"}), 400
            
            # Insertar según la tabla
            if tabla == 'solucion':
                cur.execute(f"INSERT INTO solución (solucion) VALUES (%s)", (valor,))
            elif tabla == 'detalle_revision':
                cur.execute(f"INSERT INTO descripción (descripción) VALUES (%s)", (valor,))
            else:
                cur.execute(f"INSERT INTO {tabla} ({columna}) VALUES (%s)", (valor,))
            
            conn.commit()
            return jsonify({"message": "Agregado correctamente"}), 201
            
    except Exception as e:
        print(f"Error en gestión de catálogos {tabla}: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn: conn.close()

@app.route('/api/catalogos/<tabla>/<int:id>', methods=['DELETE'])
def eliminar_catalogo(tabla, id):
    conn = get_db_connection()
    if not conn: return jsonify({"error": "Error de conexión"}), 500
    
    try:
        cur = conn.cursor()
        # Eliminar según la tabla
        if tabla == 'solucion':
            cur.execute("DELETE FROM solución WHERE id = %s", (id,))
        elif tabla == 'detalle_revision':
            cur.execute("DELETE FROM descripción WHERE id = %s", (id,))
        else:
            cur.execute(f"DELETE FROM {tabla} WHERE id = %s", (id,))
        
        conn.commit()
        return jsonify({"message": "Eliminado correctamente"}), 200
    except Exception as e:
        print(f"Error eliminando de {tabla}: {e}")
        return jsonify({"error": str(e)}), 500
    finally:
        if conn: conn.close()

# --- RUTA TÉCNICOS ---
@app.route('/api/tecnicos', methods=['GET'])
def get_tecnicos():
    conn = get_db_connection()
    if not conn: return jsonify([])
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT t.id, t.nombre, t.primer_apellido, t.activo, e.especialidad 
            FROM tecnicos t
            LEFT JOIN especialidad e ON t.id_especialidad = e.id
            ORDER BY t.id ASC
        """)
        return jsonify(cur.fetchall())
    except Exception as e:
        print(f"Error obteniendo técnicos: {e}")
        return jsonify([])
    finally:
        if conn: conn.close()

# --- RUTA CLIENTES ---
@app.route('/api/clientes', methods=['GET'])
def get_clientes():
    conn = get_db_connection()
    if not conn: return jsonify([])
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT c.id, c.nombre, c.primer_apellido, c.activo, e.empresa 
            FROM cliente c
            LEFT JOIN empresas e ON c.id_empresa = e.id
        """)
        return jsonify(cur.fetchall())
    except Exception as e:
        print(f"Error obteniendo clientes: {e}")
        return jsonify([])
    finally:
        if conn: conn.close()

# --- RUTA REPORTE COMPLETO (FICHAS) ---
@app.route('/api/reporte-completo', methods=['GET'])
def get_reporte():
    conn = get_db_connection()
    if not conn: return jsonify([])
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        # Traemos todos los datos necesarios para filtrar en el frontend
        query = """
            SELECT 
                ft.id as id_ficha,
                t.estado,
                t.fecha_creacion,
                fr.falla as falla_ticket,
                ft.observacion as obs_tecnica,
                re.observacion as obs_extra,
                res.revisión as estado_revision,
                rr.observacion as obs_refaccion,
                CONCAT(tec.nombre, ' ', tec.primer_apellido) as tecnico_nombre
            FROM fichas_tecnicas ft
            JOIN tickets t ON ft.id_ticket = t.id
            LEFT JOIN falla_reportada fr ON t.id_falla_reportada = fr.id
            LEFT JOIN reporte_extra re ON ft.id = re.id_fichaTecnica
            LEFT JOIN resumen res ON ft.id = res.id_fichaTecnica
            LEFT JOIN reporte_refaccion rr ON ft.id = rr.id_fichas_tecnicas
            LEFT JOIN tecnicos tec ON ft.id_tecnico = tec.id
        """
        cur.execute(query)
        data = cur.fetchall()
        for d in data:
            if d['fecha_creacion']: 
                d['fecha_creacion'] = d['fecha_creacion'].strftime('%Y-%m-%d')
        return jsonify(data)
    except Exception as e: 
        print(f"Error obteniendo reportes: {e}")
        return jsonify([])
    finally: 
        if conn: conn.close()

if __name__ == '__main__':
    app.run(debug=True, port=5000)