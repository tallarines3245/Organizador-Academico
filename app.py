from flask import Flask, render_template, request, redirect, url_for, flash
import os
import sqlite3
from sqlite3 import Error
app = Flask(__name__)
app.secret_key = "un_mono_nado_en_un_cactus_por_su_celular"
@app.route('/')
def inicio():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE estado = 'Pendiente'")
    total_pendiente = cursor.fetchone()
    t_pendientes = total_pendiente[0]
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE estado = 'En proceso'")
    total_en_proceso = cursor.fetchone()
    t_en_proceso = total_en_proceso[0]
    cursor.execute("SELECT COUNT(*) FROM actividades WHERE estado = 'Hecha'")
    total_hechas = cursor.fetchone()
    t_hechas = total_hechas[0]
    total_general = t_pendientes + t_en_proceso + t_hechas
    if total_general > 0:
        porcentage = (t_hechas/total_general) *100
        porcentage = round(porcentage,1)
    else:
        porcentage = 0
    #--------------------------------------------------------------------------------------------}
    cursor.execute("""SELECT a.*, m.nombre as nombre_materia
        FROM actividades a
        JOIN materias m ON a.materia_id = m.id
        WHERE a.prioridad = 'Alta'
        AND a.estado IN ('Pendiente', 'En proceso')
        ORDER BY 
        CASE a.estado 
            WHEN 'Pendiente' THEN 1 
            WHEN 'En proceso' THEN 2 
        END
        LIMIT 5""")
    prioritarias = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template("inicio.html",pendientes=t_pendientes, proceso=t_en_proceso, hechas=t_hechas, total=total_general, progreso=porcentage, prioritarias=prioritarias)
#---------------------materia--------------------------
@app.route('/materias')
def materias():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM materias")
    lista_materias = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template("materias.html", materias=lista_materias)
#----------------semana-------------------------
@app.route('/semana')
def semana():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT MAX(numero_semana) FROM circular_semana")
    resultado = cursor.fetchone() 
    if resultado[0] is None:
        ultima_semana = 1
    else:
        ultima_semana = resultado[0]
    semana_parametro = request.args.get('num')
    if semana_parametro is None:
        semana_actual = ultima_semana
    else:
        semana_actual = int(semana_parametro)
    mostrar_anterior = True
    if semana_actual <= 1:
        mostrar_anterior = False
    cursor.execute("SELECT * FROM materias")
    lista_materias = cursor.fetchall()
    cursor.execute("SELECT * FROM circular_semana WHERE numero_semana = ?", (semana_actual,))
    circulares = cursor.fetchall()
    circular_dict = {}
    for fila in circulares:
        circular_dict[fila['materia_id']] = fila['numero_actividad']
    cursor.close()
    conexion.close()
    return render_template("semana.html", semana_actual=semana_actual, mostrar_anterior=mostrar_anterior, lista_materias=lista_materias, circulares_dict=circular_dict)
@app.route('/semana/guardar', methods=['POST'])
def guardar_semana():
    numero_semana = request.form["numero_semana"]
    materia_id = request.form["materia_id"]
    numero_actividad = request.form["numero_actividad"]
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("INSERT INTO circular_semana (numero_semana, materia_id, numero_actividad) VALUES (?, ?, ?)", (numero_semana, materia_id, numero_actividad))
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for('semana', num=numero_semana))
#--------------planificador------------------------
@app.route('/planificador')
def planificador():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT dia, materia FROM horario_clases")
    clases_guardadas = cursor.fetchall()
    cursor.execute("""SELECT a.*, m.nombre as nombre_materia
        FROM actividades a
        JOIN materias m ON a.materia_id = m.id
        WHERE a.estado IN ('Pendiente', 'En proceso') 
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
            a.preguntas ASC""")
    actividades_ordenadas = cursor.fetchall()
    materias_por_dia = {}
    for clase in clases_guardadas:
        dia = clase['dia'] 
        materia = clase['materia']
        
        if dia not in materias_por_dia:
            materias_por_dia[dia] = []
        materias_por_dia[dia].append(materia)
    recomendaciones = {}
    for dia, lista_materias in materias_por_dia.items():
        recomendaciones[dia] = None
        for actividad in actividades_ordenadas:
            if actividad['nombre_materia'] in lista_materias:
                recomendaciones[dia] = actividad
                break
    return render_template("planificador.html", recomendaciones=recomendaciones)
#--------------------MATERIA------------------------
@app.route('/agregar_materia', methods=['POST'])
def agregar_materia():
    if request.method == 'POST':
        nombre = request.form["nombre"]
        color = request.form["color"]
        actividades = request.form["total_actividades"]
        enviar = obtener_conexion()
        cursor = enviar.cursor()
        cursor.execute("INSERT INTO materias(nombre, color, total_actividades) VALUES(?,?,?)", (nombre, color, actividades))
        enviar.commit()
        enviar.close()
        return redirect(url_for('materias'))
@app.route('/eliminar_materia/<int:id>')
def eliminar_materia(id):
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM actividades WHERE materia_id = ?", (id,))
    cursor.execute("DELETE FROM materias WHERE id = ?", (id,))
    conexion.commit()
    conexion.close()
    return redirect(url_for('materias'))
@app.route('/materia/<int:id>')
def detalle_materia(id):
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM materias WHERE id = ?", (id,))
    materia = cursor.fetchone() 
    if materia is None:
        cursor.close()
        conexion.close()
        return "Materia no encontrada", 404
    cursor.execute("SELECT * FROM actividades WHERE materia_id = ?", (id,))
    actividades = cursor.fetchall()
    cursor.close()
    conexion.close()
    return render_template("detalle_materia.html", materia = materia, actividades = actividades)
@app.route('/materia/<int:id>/agregar_actividad', methods=['GET', 'POST'])
def agregar_actividad(id):
    if request.method == 'POST':
        titulo = request.form["titulo"]
        preguntas = request.form["preguntas"]
        estado = request.form["estado"]
        prioridad = request.form["prioridad"]
        tiempo_estimado = request.form["tiempo_estimado"]
        tiempo_real = request.form.get("tiempo_real")
        conexion = obtener_conexion()
        cursor = conexion.cursor()
        cursor.execute("SELECT COUNT(*) FROM actividades WHERE materia_id = ?", (id,))
        resultado1 = cursor.fetchone()
        actuales = resultado1[0]
        cursor.execute("SELECT total_actividades FROM materias WHERE id = ?", (id,))
        resultado2 = cursor.fetchone()
        if resultado2 is None:
            cursor.close()
            conexion.close()
            return redirect(url_for('materias'))
        limite = resultado2[0]
        if actuales >= limite:
            flash("Has alcanzado el límite de actividades para esta materia", "error")
            cursor.close()
            conexion.close()
            return redirect(url_for('agregar_actividad', id=id))
        else:
            cursor.execute("SELECT MAX(numero) FROM actividades WHERE materia_id = ?", (id,))
            resultado = cursor.fetchone()
            if resultado[0] is None:
                nuevo_numero = 1 
            else:
                nuevo_numero = resultado[0] + 1
            cursor.execute("INSERT INTO actividades (materia_id, numero, titulo, estado, prioridad, tiempo_estimado, tiempo_real, preguntas) VALUES (?,?,?,?,?,?,?,?)", (id, nuevo_numero, titulo, estado, prioridad, tiempo_estimado, tiempo_real, preguntas))   
            conexion.commit()
            cursor.close()
            conexion.close()
            return redirect(url_for('detalle_materia', id=id))
    else:
        return render_template("agregar_actividad.html", materia_id=id)
@app.route('/actividad/<int:id>/cambiar_estado', methods=['POST'])
def cambiar_estado(id):
    nuevo_estado = request.form["nuevo_estado"]
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT materia_id FROM actividades WHERE id = ?", (id,))
    resultado = cursor.fetchone()
    id_materia = resultado[0]
    cursor.execute("UPDATE actividades SET estado = ? WHERE id = ?", (nuevo_estado, id))
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for("detalle_materia", id=id_materia ))  
@app.route('/actividad/<int:id>/eliminar', methods=['GET'])
def eliminar_actividad(id):
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT materia_id FROM actividades WHERE id = ?", (id,))
    resultado = cursor.fetchone()
    if resultado is None:
        cursor.close()
        conexion.close()
        return redirect(url_for("materias"))
    id_materia = resultado[0]
    cursor.execute("DELETE FROM actividades WHERE id = ?", (id,))
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for("detalle_materia", id=id_materia))
#---------------------------------HORARIO------------------------------------------
@app.route('/horario/guardar', methods=['POST'])
def guardar_horario():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    dias = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes", "Sabado", "Domingo"]
    for dia in dias:
        nombre_campo = dia.lower() + "_salida"
        hora_salida = request.form.get(nombre_campo)
        compromiso = dia.lower() + "_compromiso"
        el_compromiso = request.form.get(compromiso)
        tiempo_libre = dia.lower() + "_tiempo_libre"
        libre = request.form.get(tiempo_libre)
        Notas = dia.lower() + "_notas"
        la_nota = request.form.get(Notas)
        cursor.execute("SELECT id FROM horario WHERE dia = ?", (dia,))
        existe = cursor.fetchone()
        if existe is not None:
            cursor.execute("UPDATE horario SET hora_salida = ?, compromiso = ?, tiempo_libre = ?, notas = ? WHERE dia = ?",(hora_salida, el_compromiso, libre, la_nota, dia))
        else:
            cursor.execute("INSERT INTO horario (dia, hora_salida, compromiso, tiempo_libre, notas) VALUES (?, ?, ?, ?, ?)",(dia, hora_salida, el_compromiso, libre, la_nota))
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for('horario'))
@app.route('/horario')
def horario():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("SELECT * FROM horario")
    registros = cursor.fetchall()
    quiere_editar = request.args.get('editar')
    if quiere_editar == "1" or len(registros) == 0: 
        modo = "edicion"
    else:
        modo = "lectura"   
    datos_horario = {}
    for fila in registros:
        datos_horario[fila['dia']] = fila
    cursor.execute("SELECT dia, bloque, materia FROM horario_clases")
    filas_clases = cursor.fetchall()   
    quiere_editar_clases = request.args.get('editar_clases')
    if quiere_editar_clases == "1" or len(filas_clases) == 0: 
        modo_clases = "edicion"
    else:
        modo_clases = "lectura"      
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
    return render_template("horario.html", modo=modo, datos=datos_horario, modo_clases=modo_clases, datos_clases=datos_clases)
@app.route('/horario/borrar', methods=['POST'])
def borrar_horario():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM horario") 
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for('horario'))
@app.route('/horario-clases/guardar', methods=['POST'])
def guardar_horario_clases():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    dias = ["Lunes", "Martes", "Miercoles", "Jueves", "Viernes"]
    for dia in dias:
        for bloque in range(1,8):
            texto = str(bloque)
            nombre_del_input = "materia_" + dia + "_" + texto
            materia_valor = request.form.get(nombre_del_input)
            cursor.execute("SELECT id FROM horario_clases WHERE dia = ? AND bloque = ?", (dia, bloque))
            existe = cursor.fetchone()
            if existe is not None:
                cursor.execute("UPDATE horario_clases SET materia = ? WHERE dia = ? AND bloque = ?", (materia_valor, dia, bloque))
            else:
                cursor.execute("INSERT INTO horario_clases (dia, bloque, materia) VALUES (?, ?, ?)", (dia, bloque, materia_valor))
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for('horario'))
@app.route('/horario-clases/borrar', methods=['POST'])
def borrar_horario_clases():
    conexion = obtener_conexion()
    cursor = conexion.cursor()
    cursor.execute("DELETE FROM horario_clases") 
    conexion.commit()
    cursor.close()
    conexion.close()
    return redirect(url_for('horario'))
#..................................................................................
def obtener_conexion():
    try:
        conexion = sqlite3.connect("database.db")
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
            cursor.execute("CREATE TABLE IF NOT EXISTS materias(id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, color TEXT, total_actividades INTEGER)")
            cursor.execute("CREATE TABLE IF NOT EXISTS actividades(id INTEGER PRIMARY KEY AUTOINCREMENT, materia_id INTEGER, numero INTEGER, titulo TEXT NOT NULL, estado TEXT, prioridad TEXT, tiempo_estimado REAL, tiempo_real INTEGER, preguntas INTEGER)")
            cursor.execute("CREATE TABLE IF NOT EXISTS horario(id INTEGER PRIMARY KEY AUTOINCREMENT, dia TEXT, hora_salida TEXT, compromiso TEXT, tiempo_libre INTEGER, notas TEXT)")
            cursor.execute("CREATE TABLE IF NOT EXISTS horario_clases(id INTEGER PRIMARY KEY AUTOINCREMENT, dia TEXT, bloque INTEGER, materia TEXT)")
            cursor.execute("CREATE TABLE IF NOT EXISTS circular_semana(id INTEGER PRIMARY KEY AUTOINCREMENT, numero_semana INTEGER, materia_id INTEGER, numero_actividad TEXT, fecha_registro TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY (materia_id) REFERENCES materias(id))")
            conexion.commit()
        except sqlite3.Error as e:
            print(f"error al crear la tabla: {e}")
        finally:
            conexion.close()
crear_tabla()

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)