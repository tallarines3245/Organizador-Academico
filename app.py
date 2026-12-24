import os
import sqlite3
import re
from sqlite3 import Error
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", os.urandom(32).hex())
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE = os.environ.get("DATABASE_PATH", os.path.join(BASE_DIR, "database.db"))
ESTADOS = ("Pendiente", "En proceso", "Hecha")
PRIORIDADES = ("Alta", "Media", "Baja")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
def a_entero(texto, minimo=0, maximo=1000000):
    texto = (texto or "").strip()
    if not (texto.isascii() and texto.isdigit()):
        return None
    numero = int(texto)
    return numero if minimo <= numero <= maximo else None
def a_decimal(texto, minimo=0, maximo=1000):
    try:
        numero = float((texto or "").strip().replace(",", "."))
    except ValueError:
        return None
    return numero if minimo <= numero <= maximo else None
@app.errorhandler(OverflowError)
def numero_demasiado_grande(error):
    return render_template(
        "error.html",
        titulo="No encontrado",
        mensaje="El recurso solicitado no existe o tiene un identificador inválido.",
        volver_url="/",
        volver_texto="← Ir al inicio"
    ), 404
@app.errorhandler(404)
def no_encontrado(error):
    return render_template(
        "error.html",
        titulo="Página no encontrada",
        mensaje="La página que buscas no existe.",
        volver_url="/",
        volver_texto="← Ir al inicio"
    ), 404
@app.errorhandler(500)
def error_interno(error):
    return render_template(
        "error.html",
        titulo="Error interno",
        mensaje="Algo salió mal. Intenta de nuevo en unos momentos.",
        volver_url="/",
        volver_texto="← Ir al inicio"
    ), 500
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("usuario_id"):
            flash("Debes iniciar sesión para continuar.", "error")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper
@app.route('/registro', methods=['GET', 'POST'])
def registro():
    if session.get('usuario_id'):
        return redirect(url_for('inicio'))
    if request.method == 'POST':
        usuario = request.form.get('usuario', '').strip()
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')
        if not (3 <= len(usuario) <= 30) or not usuario.replace('_', '').isalnum():
            flash('El usuario debe tener entre 3 y 30 caracteres (letras, números o guion bajo).', 'error')
            return redirect(url_for('registro'))
        if len(password) < 6:
            flash('La contraseña debe tener al menos 6 caracteres.', 'error')
            return redirect(url_for('registro'))
        if password != password2:
            flash('Las contraseñas no coinciden.', 'error')
            return redirect(url_for('registro'))
        conexion = obtener_conexion()
        cursor = conexion.cursor()
        cursor.execute('SELECT id FROM usuarios WHERE lower(usuario) = lower(?)', (usuario,))
        if cursor.fetchone() is not None:
            cursor.close()
            conexion.close()
            flash('Ese nombre de usuario ya está en uso.', 'error')
            return redirect(url_for('registro'))
        cursor.execute(
            'INSERT INTO usuarios (usuario, password_hash) VALUES (?, ?)',
            (usuario, generate_password_hash(password))
        )
        conexion.commit()
        cursor.close()
        conexion.close()
        flash('Cuenta creada correctamente. Ahora puedes iniciar sesión.', 'success')
        return redirect(url_for('login'))
    return render_template('registro.html')
@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('usuario_id'):
        return redirect(url_for('inicio'))
    if request.method == 'POST':
        usuario = request.form.get('usuario', '').strip()
        password = request.form.get('password', '')
        conexion = obtener_conexion()
        cursor = conexion.cursor()
        cursor.execute(
            'SELECT id, usuario, password_hash FROM usuarios WHERE lower(usuario) = lower(?)',
            (usuario,)
        )
        fila = cursor.fetchone()
        cursor.close()
        conexion.close()
        if fila is None or not check_password_hash(fila['password_hash'], password):
            flash('Usuario o contraseña incorrectos.', 'error')
            return redirect(url_for('login'))
        session['usuario_id'] = fila['id']
        session['usuario_nombre'] = fila['usuario']
        flash(f'Bienvenido, {fila["usuario"]}.', 'success')
        next_url = request.args.get('next') or request.form.get('next')
        if next_url and next_url.startswith('/') and not next_url.startswith('//'):
            return redirect(next_url)
        return redirect(url_for('inicio'))
    return render_template('login.html')
@app.route('/logout')
def logout():
    session.clear()
    flash('Sesión cerrada.', 'success')
    return redirect(url_for('login'))
@app.route('/')
@login_required
def inicio():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE usuario_id = ? AND estado = 'Pendiente'", (uid,))
    t_pendientes = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE usuario_id = ? AND estado = 'En proceso'", (uid,))
    t_en_proceso = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE usuario_id = ? AND estado = 'Hecha'", (uid,))
    t_hechas = cursor.fetchone()[0]
    total_general = t_pendientes + t_en_proceso + t_hechas
    if total_general > 0:
        porcentage = round((t_hechas / total_general) * 100, 1)
    else:
        porcentage = 0
    cursor.execute("""SELECT a.*, m.nombre as nombre_materia
        FROM actividades a
        JOIN materias m ON a.materia_id = m.id
        WHERE a.usuario_id = ?
        AND a.prioridad = 'Alta'
        AND a.estado IN ('Pendiente', 'En proceso')
        ORDER BY
        CASE a.estado
            WHEN 'Pendiente' THEN 1
            WHEN 'En proceso' THEN 2
        END
        LIMIT 5""", (uid,))
    prioritarias = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template(
        "inicio.html",
        pendientes=t_pendientes,
        proceso=t_en_proceso,
        hechas=t_hechas,
        total=total_general,
        progreso=porcentage,
        prioritarias=prioritarias
    )
#---------------------materia--------------------------
@app.route('/materias')
@login_required
def materias():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()

    cursor.execute("""
        SELECT m.*,
        COUNT(a.id) AS total_reales,
        SUM(CASE WHEN a.estado = 'Hecha' THEN 1 ELSE 0 END) AS hechas,
        SUM(CASE WHEN a.estado = 'En proceso' THEN 1 ELSE 0 END) AS en_proceso,
        SUM(CASE WHEN a.estado = 'Pendiente' THEN 1 ELSE 0 END) AS pendientes
        FROM materias m
        LEFT JOIN actividades a ON a.materia_id = m.id
        WHERE m.usuario_id = ?
        GROUP BY m.id
    """, (uid,))
    filas = cursor.fetchall()
    lista_materias = []
    for fila in filas:
        total = fila["total_reales"] or 0
        hechas = fila["hechas"] or 0
        en_proceso = fila["en_proceso"] or 0
        if total == 0:
            estado_texto = "Sin actividades"
            estado_color = "#9ca3af"
        elif hechas == total:
            estado_texto = "Completada"
            estado_color = "#28a745"
        elif hechas > 0 or en_proceso > 0:
            estado_texto = "En progreso"
            estado_color = "#ffc107"
        else:
            estado_texto = "Pendiente"
            estado_color = "#ff4d4d"
        lista_materias.append({
            "id": fila["id"],
            "nombre": fila["nombre"],
            "color": fila["color"],
            "total_actividades": fila["total_actividades"],
            "creadas": total,
            "estado_texto": estado_texto,
            "estado_color": estado_color
        })
    cursor.close()
    conexion.close()
    return render_template("materias.html", materias=lista_materias)
#----------------semana-------------------------
@app.route('/semana')
@login_required
def semana():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT MAX(numero_semana) FROM circular_semana WHERE usuario_id = ?", (uid,))
    resultado = cursor.fetchone()
    ultima_semana = 1 if resultado[0] is None else resultado[0]
    semana_parametro = request.args.get('num')
    if semana_parametro is None or str(semana_parametro).strip() == "":
        semana_actual = ultima_semana
    else:
        semana_actual = a_entero(semana_parametro, 1, 9999) or ultima_semana
    mostrar_anterior = semana_actual > 1
    cursor.execute("SELECT * FROM materias WHERE usuario_id = ?", (uid,))
    lista_materias = cursor.fetchall()
    cursor.execute(
        "SELECT * FROM circular_semana WHERE numero_semana = ? AND usuario_id = ?",
        (semana_actual, uid)
    )
    circulares = cursor.fetchall()
    circular_dict = {}
    for fila in circulares:
        circular_dict[fila['materia_id']] = fila['numero_actividad']
    cursor.close()
    conexion.close()
    return render_template(
        "semana.html",
        semana_actual=semana_actual,
        mostrar_anterior=mostrar_anterior,
        lista_materias=lista_materias,
        circulares_dict=circular_dict
    )
@app.route('/semana/guardar', methods=['POST'])
@login_required
def guardar_semana():
    uid = session['usuario_id']
    numero_semana = a_entero(request.form.get("numero_semana"), 1, 9999)
    materia_id = a_entero(request.form.get("materia_id"), 1, 2147483647)
    numero_actividad = request.form.get("numero_actividad", "").strip()
    if numero_semana is None or materia_id is None:
        flash("Datos de semana o materia inválidos.", "error")
        return redirect(url_for('semana'))
    if not numero_actividad:
        flash("Debes ingresar al menos un número de actividad.", "error")
        return redirect(url_for('semana', num=numero_semana))
    if len(numero_actividad) > 100:
        flash("El texto de actividades es demasiado largo.", "error")
        return redirect(url_for('semana', num=numero_semana))
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT id FROM materias WHERE id = ? AND usuario_id = ?", (materia_id, uid))
    if cursor.fetchone() is None:
        cursor.close()
        conexion.close()
        flash("Esa materia no existe o no te pertenece.", "error")
        return redirect(url_for('semana', num=numero_semana))
    cursor.execute(
        "SELECT id FROM circular_semana WHERE numero_semana = ? AND materia_id = ? AND usuario_id = ?",
        (numero_semana, materia_id, uid)
    )
    if cursor.fetchone() is not None:
        cursor.close()
        conexion.close()
        flash("Esta materia ya tiene actividades registradas para esta semana.", "error")
        return redirect(url_for('semana', num=numero_semana))
    cursor.execute(
        "INSERT INTO circular_semana (usuario_id, numero_semana, materia_id, numero_actividad) VALUES (?, ?, ?, ?)",
        (uid, numero_semana, materia_id, numero_actividad)
    )
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Actividades registradas correctamente.", "success")
    return redirect(url_for('semana', num=numero_semana))
#--------------planificador------------------------
@app.route('/planificador')
@login_required
def planificador():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT dia, materia FROM horario_clases WHERE usuario_id = ?", (uid,))
    clases_guardadas = cursor.fetchall()
    cursor.execute("""
        SELECT a.*, m.nombre as nombre_materia
        FROM actividades a
        JOIN materias m ON a.materia_id = m.id
        WHERE a.usuario_id = ? AND m.usuario_id = ?
        AND a.estado IN ('Pendiente', 'En proceso')
        ORDER BY
            CASE a.estado
                WHEN 'Pendiente' THEN 1
                WHEN 'En proceso' THEN 2
            END ASC,
            CASE a.prioridad
                WHEN 'Alta' THEN 1
                WHEN 'Media' THEN 2
                WHEN 'Baja' THEN 3
            END ASC,
            COALESCE(a.preguntas, 0) ASC
    """, (uid, uid))
    actividades_ordenadas = cursor.fetchall()
    cursor.close()
    conexion.close()
    def normalizar(texto):
        if texto is None:
            return ""
        texto = str(texto).strip().lower()
        for a, b in {"á": "a", "é": "e", "í": "i", "ó": "o", "ú": "u"}.items():
            texto = texto.replace(a, b)
        return texto
    dias_semana = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes"]
    materias_por_dia = {dia: [] for dia in dias_semana}
    for clase in clases_guardadas:
        dia = clase['dia']
        materia = normalizar(clase['materia'])
        if dia in materias_por_dia and materia:
            materias_por_dia[dia].append(materia)
    recomendaciones = {}
    actividades_asignadas = set()
    for dia in dias_semana:
        recomendaciones[dia] = None
        for actividad in actividades_ordenadas:
            nombre_act = normalizar(actividad['nombre_materia'])
            if nombre_act in materias_por_dia[dia] and actividad['id'] not in actividades_asignadas:
                recomendaciones[dia] = actividad
                actividades_asignadas.add(actividad['id'])
                break
    return render_template("planificador.html", recomendaciones=recomendaciones)
@app.route('/planificador/detalle/<int:actividad_id>')
@login_required
def detalle_recomendacion(actividad_id):
    uid = session['usuario_id']
    dia = request.args.get('dia', '')
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("""
        SELECT a.*, m.nombre AS nombre_materia
        FROM actividades a
        JOIN materias m ON a.materia_id = m.id
        WHERE a.id = ? AND a.usuario_id = ? AND m.usuario_id = ?
    """, (actividad_id, uid, uid))
    fila_act = cursor.fetchone()
    if fila_act is None:
        cursor.close()
        conexion.close()
        flash("La actividad ya no existe o fue eliminada.", "error")
        return redirect(url_for('planificador'))
    actividad = dict(fila_act)
    if "preguntas" not in actividad and "cantidad_preguntas" in actividad:
        actividad["preguntas"] = actividad["cantidad_preguntas"]
    actividad["preguntas"] = actividad.get("preguntas") or 0
    cursor.execute("SELECT * FROM horario WHERE dia = ? AND usuario_id = ?", (dia, uid))
    fila_disp = cursor.fetchone()
    disponibilidad = dict(fila_disp) if fila_disp else None
    cursor.execute(
        "SELECT bloque FROM horario_clases WHERE dia = ? AND materia = ? AND usuario_id = ? ORDER BY bloque",
        (dia, actividad.get("nombre_materia"), uid)
    )
    bloques = [dict(b) for b in cursor.fetchall()]
    cursor.close()
    conexion.close()
    motivos = []
    if dia:
        motivos.append(f"Tu horario de clases marca {actividad.get('nombre_materia')} el día {dia}.")
    if disponibilidad:
        salida = disponibilidad.get("hora_salida") or "sin registrar"
        comp = disponibilidad.get("compromiso") or "sin compromisos anotados"
        libre = disponibilidad.get("tiempo_libre")
        libre_txt = "no registrado" if libre in (None, "") else f"{libre} h"
        motivos.append(
            f"Ese día sales a las {salida}, tienes como compromiso: {comp}, y tu tiempo libre anotado es {libre_txt}."
        )
        try:
            libre_num = float(str(libre).lower().replace("horas", "").replace("hora", "").replace("h", "").strip())
            est_num = float(actividad.get("tiempo_estimado") or 0)
            if est_num > 0:
                if libre_num >= est_num:
                    motivos.append(f"Tu tiempo libre ({libre_num:g} h) alcanza para completar esta actividad (estimada en {est_num:g} h).")
                else:
                    motivos.append(f"Tu tiempo libre ({libre_num:g} h) es menor al tiempo estimado ({est_num:g} h); te conviene dividirla o avanzar una parte.")
        except (ValueError, TypeError):
            pass
    else:
        motivos.append("Aún no has registrado tu horario de disponibilidad para este día.")
    motivos.append(
        f"El sistema la eligió primero porque está en estado '{actividad.get('estado')}' "
        f"(las Pendientes van antes que las En proceso), tiene prioridad '{actividad.get('prioridad')}' "
        f"y tiene {actividad.get('preguntas', 0)} preguntas."
    )
    return render_template(
        "mas_info.html",
        actividad=actividad,
        dia=dia,
        disponibilidad=disponibilidad,
        bloques=bloques,
        motivos=motivos
    )
#--------------------MATERIA------------------------
@app.route('/agregar_materia', methods=['POST'])
@login_required
def agregar_materia():
    uid = session['usuario_id']
    nombre = request.form.get("nombre", "").strip()
    color = request.form.get("color", "").strip()
    actividades_raw = request.form.get("total_actividades", "").strip()
    if not (4 <= len(nombre) <= 100):
        flash("El nombre de la materia debe tener entre 4 y 100 caracteres.", "error")
        return redirect(url_for('materias'))
    if not COLOR_RE.match(color):
        flash("Color de importancia inválido.", "error")
        return redirect(url_for('materias'))
    actividades = a_entero(actividades_raw, 1, 20)
    if actividades is None:
        flash("El número de actividades debe ser un entero entre 1 y 20.", "error")
        return redirect(url_for('materias'))
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute(
        "INSERT INTO materias (usuario_id, nombre, color, total_actividades) VALUES (?, ?, ?, ?)",
        (uid, nombre, color, actividades)
    )
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Materia agregada correctamente.", "success")
    return redirect(url_for('materias'))
@app.route('/eliminar_materia/<int:id>', methods=['POST'])
@login_required
def eliminar_materia(id):
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT id FROM materias WHERE id = ? AND usuario_id = ?", (id, uid))
    if cursor.fetchone() is None:
        cursor.close()
        conexion.close()
        flash("Materia no encontrada.", "error")
        return redirect(url_for('materias'))
    cursor.execute("DELETE FROM circular_semana WHERE materia_id = ? AND usuario_id = ?", (id, uid))
    cursor.execute("DELETE FROM actividades WHERE materia_id = ? AND usuario_id = ?", (id, uid))
    cursor.execute("DELETE FROM materias WHERE id = ? AND usuario_id = ?", (id, uid))
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Materia eliminada correctamente.", "success")
    return redirect(url_for('materias'))
@app.route('/materia/<int:id>')
@login_required
def detalle_materia(id):
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM materias WHERE id = ? AND usuario_id = ?", (id, uid))
    materia = cursor.fetchone()
    if materia is None:
        cursor.close()
        conexion.close()
        return render_template(
            "error.html",
            titulo="Materia no encontrada",
            mensaje="La materia que buscas no existe o no te pertenece.",
            volver_url="/materias",
            volver_texto="← Volver a mis materias"
        ), 404
    cursor.execute("SELECT * FROM actividades WHERE materia_id = ? AND usuario_id = ?", (id, uid))
    actividades = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template("detalle_materia.html", materia=materia, actividades=actividades)
@app.route('/materia/<int:id>/agregar_actividad', methods=['GET', 'POST'])
@login_required
def agregar_actividad(id):
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT total_actividades FROM materias WHERE id = ? AND usuario_id = ?", (id, uid))
    materia = cursor.fetchone()
    if materia is None:
        cursor.close()
        conexion.close()
        flash("Esa materia no existe.", "error")
        return redirect(url_for('materias'))
    if request.method == 'POST':
        titulo = request.form.get("titulo", "").strip()
        preguntas = a_entero(request.form.get("preguntas") or "0", 0, 1000)
        estado = request.form.get("estado", "")
        prioridad = request.form.get("prioridad", "")
        tiempo_estimado = a_decimal(request.form.get("tiempo_estimado"), 1, 24)
        tiempo_real_texto = request.form.get("tiempo_real", "").strip()
        tiempo_real = a_decimal(tiempo_real_texto, 0, 24) if tiempo_real_texto else None
        error = None
        if not titulo or len(titulo) > 100:
            error = "El título es obligatorio y debe tener máximo 100 caracteres."
        elif preguntas is None:
            error = "Las preguntas deben ser un número entre 0 y 1000."
        elif estado not in ESTADOS or prioridad not in PRIORIDADES:
            error = "Estado o prioridad inválidos."
        elif tiempo_estimado is None:
            error = "El tiempo estimado debe ser un número entre 1 y 24 horas."
        elif tiempo_real_texto and tiempo_real is None:
            error = "El tiempo real debe ser un número entre 0 y 24 horas."
        if error:
            cursor.close()
            conexion.close()
            flash(error, "error")
            return redirect(url_for('agregar_actividad', id=id))
        cursor.execute("SELECT COUNT(*) FROM actividades WHERE materia_id = ? AND usuario_id = ?", (id, uid))
        actuales = cursor.fetchone()[0]
        if actuales >= (materia[0] or 0):
            cursor.close()
            conexion.close()
            flash("Has alcanzado el límite de actividades para esta materia.", "error")
            return redirect(url_for('agregar_actividad', id=id))
        cursor.execute("SELECT MAX(numero) FROM actividades WHERE materia_id = ? AND usuario_id = ?", (id, uid))
        resultado = cursor.fetchone()
        nuevo_numero = 1 if resultado[0] is None else resultado[0] + 1
        cursor.execute(
            "INSERT INTO actividades (usuario_id, materia_id, numero, titulo, estado, prioridad, tiempo_estimado, tiempo_real, preguntas) VALUES (?,?,?,?,?,?,?,?,?)",
            (uid, id, nuevo_numero, titulo, estado, prioridad, tiempo_estimado, tiempo_real, preguntas)
        )
        conexion.commit()
        cursor.close()
        conexion.close()
        flash("Actividad agregada correctamente.", "success")
        return redirect(url_for('detalle_materia', id=id))
    cursor.close()
    conexion.close()
    return render_template("agregar_actividad.html", materia_id=id)
@app.route('/actividad/<int:id>/cambiar_estado', methods=['POST'])
@login_required
def cambiar_estado(id):
    uid = session['usuario_id']
    nuevo_estado = request.form.get("nuevo_estado", "")
    if nuevo_estado not in ESTADOS:
        flash("Estado inválido.", "error")
        return redirect(url_for("materias"))
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT materia_id FROM actividades WHERE id = ? AND usuario_id = ?", (id, uid))
    resultado = cursor.fetchone()
    if resultado is None:
        cursor.close()
        conexion.close()
        flash("La actividad ya no existe o fue eliminada.", "error")
        return redirect(url_for("planificador"))
    id_materia = resultado[0]
    cursor.execute("UPDATE actividades SET estado = ? WHERE id = ? AND usuario_id = ?", (nuevo_estado, id, uid))
    conexion.commit()
    cursor.close()
    conexion.close()
    if request.form.get("volver") == "planificador":
        return redirect(url_for("planificador"))
    return redirect(url_for("detalle_materia", id=id_materia))
@app.route('/actividad/<int:id>/eliminar', methods=['POST'])
@login_required
def eliminar_actividad(id):
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT materia_id FROM actividades WHERE id = ? AND usuario_id = ?", (id, uid))
    resultado = cursor.fetchone()
    if resultado is None:
        cursor.close()
        conexion.close()
        flash("La actividad ya no existe o fue eliminada.", "error")
        return redirect(url_for("materias"))
    id_materia = resultado[0]
    cursor.execute("DELETE FROM actividades WHERE id = ? AND usuario_id = ?", (id, uid))
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Actividad eliminada.", "success")
    return redirect(url_for("detalle_materia", id=id_materia))
#---------------------------------HORARIO------------------------------------------
@app.route('/horario/guardar', methods=['POST'])
@login_required
def guardar_horario():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    dias = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes", "Sabado", "Domingo"]
    for dia in dias:
        prefijo = dia.lower()
        hora_salida = request.form.get(prefijo + "_salida", "").strip()[:10]
        el_compromiso = request.form.get(prefijo + "_compromiso", "").strip()[:150]
        libre_raw = request.form.get(prefijo + "_tiempo_libre", "").strip()
        libre = a_entero(libre_raw, 0, 24) if libre_raw != "" else None
        la_nota = request.form.get(prefijo + "_notas", "").strip()[:150]
        cursor.execute(
            "SELECT id FROM horario WHERE dia = ? AND usuario_id = ?",
            (dia, uid)
        )
        existe = cursor.fetchone()
        if existe is not None:
            cursor.execute(
                "UPDATE horario SET hora_salida = ?, compromiso = ?, tiempo_libre = ?, notas = ? WHERE dia = ? AND usuario_id = ?",
                (hora_salida, el_compromiso, libre, la_nota, dia, uid)
            )
        else:
            cursor.execute(
                "INSERT INTO horario (usuario_id, dia, hora_salida, compromiso, tiempo_libre, notas) VALUES (?, ?, ?, ?, ?, ?)",
                (uid, dia, hora_salida, el_compromiso, libre, la_nota)
            )
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Horario de disponibilidad guardado.", "success")
    return redirect(url_for('horario'))
@app.route('/horario')
@login_required
def horario():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM horario WHERE usuario_id = ?", (uid,))
    registros = cursor.fetchall()
    quiere_editar = request.args.get('editar')
    modo = "edicion" if (quiere_editar == "1" or len(registros) == 0) else "lectura"
    datos_horario = {}
    for fila in registros:
        datos_horario[fila['dia']] = fila
    cursor.execute("SELECT dia, bloque, materia FROM horario_clases WHERE usuario_id = ?", (uid,))
    filas_clases = cursor.fetchall()
    quiere_editar_clases = request.args.get('editar_clases')
    modo_clases = "edicion" if (quiere_editar_clases == "1" or len(filas_clases) == 0) else "lectura"
    datos_clases = {}
    for fila in filas_clases:
        dia = fila["dia"]
        bloque = fila["bloque"]
        materia = fila["materia"]
        if dia not in datos_clases:
            datos_clases[dia] = {}
        datos_clases[dia][bloque] = materia
    cursor.close()
    conexion.close()
    return render_template(
        "horario.html",
        modo=modo,
        datos=datos_horario,
        modo_clases=modo_clases,
        datos_clases=datos_clases
    )
@app.route('/horario/borrar', methods=['POST'])
@login_required
def borrar_horario():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM horario WHERE usuario_id = ?", (uid,))
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Horario de disponibilidad borrado.", "success")
    return redirect(url_for('horario'))
@app.route('/horario-clases/guardar', methods=['POST'])
@login_required
def guardar_horario_clases():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    dias = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes"]
    for dia in dias:
        for bloque in range(1, 8):
            nombre_del_input = "materia_" + dia + "_" + str(bloque)
            materia_valor = request.form.get(nombre_del_input, "").strip()[:80]
            cursor.execute(
                "SELECT id FROM horario_clases WHERE dia = ? AND bloque = ? AND usuario_id = ?",
                (dia, bloque, uid)
            )
            existe = cursor.fetchone()
            if existe is not None:
                cursor.execute(
                    "UPDATE horario_clases SET materia = ? WHERE dia = ? AND bloque = ? AND usuario_id = ?",
                    (materia_valor, dia, bloque, uid)
                )
            else:
                cursor.execute(
                    "INSERT INTO horario_clases (usuario_id, dia, bloque, materia) VALUES (?, ?, ?, ?)",
                    (uid, dia, bloque, materia_valor)
                )
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Horario de clases guardado.", "success")
    return redirect(url_for('horario'))
@app.route('/horario-clases/borrar', methods=['POST'])
@login_required
def borrar_horario_clases():
    uid = session['usuario_id']
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM horario_clases WHERE usuario_id = ?", (uid,))
    conexion.commit()
    cursor.close()
    conexion.close()
    flash("Horario de clases borrado.", "success")
    return redirect(url_for('horario'))
#..................................................................................
def obtener_conexion():
    try:
        conexion = sqlite3.connect(DATABASE)
        conexion.row_factory = sqlite3.Row
        conexion.execute("PRAGMA foreign_keys = ON;") 
        return conexion
    except sqlite3.Error as e:
        print(f"error al conectar a la base de datos: {e}")
        return None
def crear_tabla():
    conexion = obtener_conexion()
    if conexion:
        try:
            cursor = conexion.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS usuarios(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS materias(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    nombre TEXT NOT NULL,
                    color TEXT,
                    total_actividades INTEGER,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS actividades(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    materia_id INTEGER,
                    numero INTEGER,
                    titulo TEXT NOT NULL,
                    estado TEXT,
                    prioridad TEXT,
                    tiempo_estimado REAL,
                    tiempo_real INTEGER,
                    preguntas INTEGER,
                    FOREIGN KEY (materia_id) REFERENCES materias(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS horario(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    dia TEXT,
                    hora_salida TEXT,
                    compromiso TEXT,
                    tiempo_libre INTEGER,
                    notas TEXT,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS horario_clases(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    dia TEXT,
                    bloque INTEGER,
                    materia TEXT,
                    FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS circular_semana(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    usuario_id INTEGER,
                    numero_semana INTEGER,
                    materia_id INTEGER,
                    numero_actividad TEXT,
                    fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (materia_id) REFERENCES materias(id)
                )
            """)
            conexion.commit()
        except sqlite3.Error as e:
            print(f"error al crear la tabla: {e}")
        finally:
            conexion.close()
crear_tabla()

if __name__ == '__main__':
    crear_tabla()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")