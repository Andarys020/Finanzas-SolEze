import os
from fastapi import FastAPI, Depends, HTTPException, Header, Request, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Float, Integer, String, DateTime, Boolean, text
from sqlalchemy.orm import declarative_base, sessionmaker
import datetime
import random
import string

# --- BASE DE DATOS ---
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL and DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
if DATABASE_URL and DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# --- MODELOS ---
class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password = Column(String)
    es_admin = Column(Boolean, default=False)
    ultima_conexion = Column(DateTime, nullable=True)

class Cuenta(Base):
    __tablename__ = "cuentas"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String) 
    codigo_invitacion = Column(String, unique=True, index=True)
    creador_id = Column(Integer)

class Miembro(Base):
    __tablename__ = "miembros"
    id = Column(Integer, primary_key=True, index=True)
    usuario_id = Column(Integer)
    cuenta_id = Column(Integer)

class Movimiento(Base):
    __tablename__ = "movimientos"
    id = Column(Integer, primary_key=True, index=True)
    cuenta_id = Column(Integer, index=True)
    usuario_id = Column(Integer)
    monto = Column(Float)
    tipo = Column(String) 
    fecha = Column(DateTime, default=datetime.datetime.utcnow)
    observacion = Column(String, nullable=True)

# --- CREAR TABLAS SI NO EXISTEN (NO BORRA DATOS) ---
Base.metadata.create_all(bind=engine)

# --- AÑADIR COLUMNA OBSERVACION SI NO EXISTE (SIN BORRAR DATOS) ---
try:
    with engine.connect() as conn:
        conn.execute(text("ALTER TABLE movimientos ADD COLUMN IF NOT EXISTS observacion VARCHAR;"))
        conn.commit()
except Exception as e:
    print(f"Aviso al actualizar columnas: {e}")

# --- CREAR O ACTUALIZAR ADMINISTRADOR ---
db = SessionLocal()
admin_user = db.query(Usuario).filter(Usuario.username == "Administrador").first()
if not admin_user:
    nuevo_admin = Usuario(username="Administrador", password="12.90m2374", es_admin=True)
    db.add(nuevo_admin)
    db.commit()
else:
    admin_user.password = "12.90m2374"
    admin_user.es_admin = True
    db.commit()
db.close()

app = FastAPI()
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

# --- ESQUEMAS ---
class UserAuth(BaseModel):
    username: str
    password: str

class NuevaCuentaReq(BaseModel):
    nombre: str

class UnirseReq(BaseModel):
    codigo: str

class MovimientoReq(BaseModel):
    cuenta_id: int
    monto: float
    observacion: str = ""

# --- PÁGINA WEB (Redirige al Login del Admin) ---
@app.get("/")
def home():
    return RedirectResponse(url="/admin", status_code=303)

# --- PANEL DE ADMINISTRACIÓN (AMPLIADO) ---
@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request):
    is_admin = request.cookies.get("admin_session") == "true"
    
    if not is_admin:
        return """
        <html>
        <head><title>Admin Login</title></head>
        <body style="font-family: Arial; display: flex; justify-content: center; align-items: center; height: 100vh; background: #222; color: white;">
            <div style="text-align: center;">
                <h2>Acceso Administrador</h2>
                <form action="/admin/login" method="post">
                    <input type="text" name="username" placeholder="Usuario" style="padding: 10px; margin: 5px;"><br>
                    <input type="password" name="password" placeholder="Contraseña" style="padding: 10px; margin: 5px;"><br>
                    <button type="submit" style="padding: 10px 20px; margin-top: 10px; cursor: pointer;">Entrar</button>
                </form>
            </div>
        </body>
        </html>
        """
    
    db = SessionLocal()
    usuarios = db.query(Usuario).all()
    
    # Obtener todos los movimientos recientes
    todos_movimientos = db.query(Movimiento).order_by(Movimiento.fecha.desc()).limit(100).all()
    
    movimientos_html = ""
    for m in todos_movimientos:
        u = db.query(Usuario).filter(Usuario.id == m.usuario_id).first()
        c = db.query(Cuenta).filter(Cuenta.id == m.cuenta_id).first()
        nombre_usuario = u.username if u else "Usuario eliminado"
        nombre_cuenta = c.nombre if c else "Cuenta eliminada"
        signo = "+" if m.tipo == "ingreso" else "-"
        color = "#4CAF50" if m.tipo == "ingreso" else "#F44336"
        observacion = f"📝 {m.observacion}" if m.observacion else ""
        movimientos_html += f"""
        <tr>
            <td>{m.fecha.strftime("%d/%m/%Y %H:%M")}</td>
            <td>{nombre_usuario}</td>
            <td>{nombre_cuenta}</td>
            <td style="color: {color}; font-weight: bold;">{signo}${m.monto}</td>
            <td>{observacion}</td>
        </tr>
        """
    
    db.close()
    
    filas = ""
    ahora = datetime.datetime.utcnow()
    for u in usuarios:
        estado = "🔴 Desconectado"
        if u.ultima_conexion and (ahora - u.ultima_conexion).total_seconds() < 300:
            estado = "🟢 En línea"
            
        boton_borrar = ""
        boton_password = ""
        if not u.es_admin:
            boton_borrar = f'<a href="/admin/eliminar/{u.id}" style="color: red; font-weight: bold; text-decoration: none;">Eliminar</a>'
            boton_password = f'<a href="/admin/cambiar_password/{u.id}" style="color: blue; font-weight: bold; text-decoration: none; margin-right: 10px;">Cambiar contraseña</a>'

        filas += f"""
        <tr>
            <td>{u.id}</td>
            <td>{u.username}</td>
            <td>{estado}</td>
            <td>{boton_password}{boton_borrar}</td>
        </tr>
        """

    return f"""
    <html>
    <head>
        <title>Panel de Admin</title>
        <style>
            body {{ font-family: Arial; background: #f4f4f9; padding: 20px; }}
            table {{ width: 100%; border-collapse: collapse; background: white; box-shadow: 0 2px 5px rgba(0,0,0,0.1); margin-bottom: 30px; }}
            th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }}
            th {{ background: #333; color: white; }}
            .form-crear {{ background: white; padding: 20px; margin-bottom: 20px; border-radius: 5px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            input, button {{ padding: 8px; margin-right: 10px; }}
            .header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }}
            .btn-salir {{ background-color: #f44336; color: white; padding: 10px 15px; text-decoration: none; border-radius: 5px; font-weight: bold; }}
            .btn-salir:hover {{ background-color: #d32f2f; }}
            h2 {{ margin-top: 30px; }}
        </style>
    </head>
    <body>
        <div class="header">
            <h1>Panel de Control</h1>
            <a href="/admin/logout" class="btn-salir">Cerrar Sesión</a>
        </div>
        
        <div class="form-crear">
            <h3>Crear Nuevo Usuario</h3>
            <form action="/admin/crear_usuario" method="post">
                <input type="text" name="username" placeholder="Nombre de Usuario" required>
                <input type="password" name="password" placeholder="Contraseña" required>
                <button type="submit">Crear Usuario</button>
            </form>
        </div>

        <h3>Lista de Usuarios</h3>
        <table>
            <tr>
                <th>ID</th>
                <th>Usuario</th>
                <th>Estado</th>
                <th>Acciones</th>
            </tr>
            {filas}
        </table>

        <h2>Movimientos Recientes</h2>
        <table>
            <tr>
                <th>Fecha</th>
                <th>Usuario</th>
                <th>Cuenta</th>
                <th>Monto</th>
                <th>Observación</th>
            </tr>
            {movimientos_html if movimientos_html else '<tr><td colspan="5">No hay movimientos</td></tr>'}
        </table>
    </body>
    </html>
    """

# --- RUTAS DE ACCIÓN DEL ADMIN ---
@app.post("/admin/login")
async def admin_login(username: str = Form(...), password: str = Form(...)):
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.username == username, Usuario.password == password, Usuario.es_admin == True).first()
    db.close()
    
    if user:
        response = RedirectResponse(url="/admin", status_code=303)
        response.set_cookie(key="admin_session", value="true", httponly=True)
        return response
    else:
        return HTMLResponse(content="<h1>Acceso denegado</h1><a href='/admin'>Volver</a>", status_code=401)

@app.get("/admin/logout")
async def admin_logout():
    response = RedirectResponse(url="/admin", status_code=303)
    response.delete_cookie("admin_session")
    return response

@app.post("/admin/crear_usuario")
async def admin_crear_usuario(username: str = Form(...), password: str = Form(...)):
    db = SessionLocal()
    if db.query(Usuario).filter(Usuario.username == username).first():
        db.close()
        return HTMLResponse(content="<h1>El usuario ya existe</h1><a href='/admin'>Volver</a>")
    
    nuevo = Usuario(username=username, password=password)
    db.add(nuevo)
    db.commit()
    db.close()
    return RedirectResponse(url="/admin", status_code=303)

# --- ELIMINAR USUARIO SIN BORRAR MOVIMIENTOS ---
@app.get("/admin/eliminar/{user_id}")
async def admin_eliminar_usuario(user_id: int, request: Request):
    if request.cookies.get("admin_session") != "true":
        return HTMLResponse(content="<h1>Acceso denegado</h1><a href='/admin'>Volver</a>", status_code=401)

    db = SessionLocal()
    try:
        user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.es_admin == False).first()
        if not user:
            db.close()
            return HTMLResponse(content="<h1>Usuario no encontrado</h1><a href='/admin'>Volver</a>", status_code=404)

        # Borramos SOLO las relaciones de miembro, NO los movimientos
        db.query(Miembro).filter(Miembro.usuario_id == user_id).delete()
        db.delete(user)
        db.commit()
    except Exception as e:
        print(f"Error eliminando usuario: {e}")
        db.rollback()
    finally:
        db.close()

    return RedirectResponse(url="/admin", status_code=303)

# --- CAMBIAR CONTRASEÑA DE USUARIO ---
@app.get("/admin/cambiar_password/{user_id}", response_class=HTMLResponse)
def admin_cambiar_password_form(user_id: int, request: Request):
    if request.cookies.get("admin_session") != "true":
        return HTMLResponse(content="<h1>Acceso denegado</h1><a href='/admin'>Volver</a>", status_code=401)

    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.es_admin == False).first()
    db.close()

    if not user:
        return HTMLResponse(content="<h1>Usuario no encontrado</h1><a href='/admin'>Volver</a>", status_code=404)

    return f"""
    <html>
    <head><title>Cambiar Contraseña</title></head>
    <body style="font-family: Arial; padding: 40px; background: #f4f4f9;">
        <h2>Cambiar contraseña de: {user.username}</h2>
        <form action="/admin/cambiar_password/{user_id}" method="post">
            <input type="password" name="new_password" placeholder="Nueva contraseña" required style="padding: 10px; margin: 5px; width: 300px;"><br>
            <button type="submit" style="padding: 10px 20px; margin-top: 10px; cursor: pointer;">Guardar</button>
        </form>
        <br>
        <a href="/admin">Volver al panel</a>
    </body>
    </html>
    """

@app.post("/admin/cambiar_password/{user_id}")
async def admin_cambiar_password(user_id: int, new_password: str = Form(...)):
    db = SessionLocal()
    try:
        user = db.query(Usuario).filter(Usuario.id == user_id, Usuario.es_admin == False).first()
        if user:
            user.password = new_password
            db.commit()
    except Exception as e:
        print(f"Error cambiando contraseña: {e}")
        db.rollback()
    finally:
        db.close()
    return RedirectResponse(url="/admin", status_code=303)

# --- API ENDPOINTS (Android) ---

@app.post("/api/login")
def login(user: UserAuth):
    db = SessionLocal()
    db_user = db.query(Usuario).filter(Usuario.username == user.username, Usuario.password == user.password).first()
    
    if db_user:
        db_user.ultima_conexion = datetime.datetime.utcnow()
        db.commit()
        user_id = db_user.id
        db.close()
        return {"user_id": user_id}
    
    db.close()
    raise HTTPException(status_code=401, detail="Credenciales incorrectas")

@app.get("/api/mis_cuentas")
def mis_cuentas(x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        miembros = db.query(Miembro).filter(Miembro.usuario_id == x_user_id).all()
        cuentas_ids = [m.cuenta_id for m in miembros]
        
        if not cuentas_ids:
            return {"cuentas": []}
            
        cuentas = db.query(Cuenta).filter(Cuenta.id.in_(cuentas_ids)).all()
        return {"cuentas": [{"id": c.id, "nombre": c.nombre, "codigo": c.codigo_invitacion} for c in cuentas]}
    except Exception as e:
        print(f"Error en mis_cuentas: {e}")
        return {"cuentas": []}
    finally:
        db.close()

@app.post("/api/crear_cuenta")
def crear_cuenta(req: NuevaCuentaReq, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        user_db = db.query(Usuario).filter(Usuario.id == x_user_id).first()
        if not user_db:
            raise HTTPException(status_code=401, detail="Usuario no válido")

        codigo = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
        nueva_cuenta = Cuenta(nombre=req.nombre, codigo_invitacion=codigo, creador_id=x_user_id)
        db.add(nueva_cuenta)
        db.commit()
        db.refresh(nueva_cuenta)
        
        cuenta_id = nueva_cuenta.id
        codigo_invitacion = nueva_cuenta.codigo_invitacion
        
        nuevo_miembro = Miembro(usuario_id=user_db.id, cuenta_id=cuenta_id)
        db.add(nuevo_miembro)
        db.commit()
        
        return {"mensaje": "Cuenta creada", "cuenta_id": cuenta_id, "codigo": codigo_invitacion, "nombre": req.nombre}
    except Exception as e:
        print(f"Error creando cuenta: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al crear la cuenta")
    finally:
        db.close()

@app.post("/api/unirse")
def unirse_cuenta(req: UnirseReq, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        cuenta = db.query(Cuenta).filter(Cuenta.codigo_invitacion == req.codigo.upper()).first()
        if not cuenta:
            raise HTTPException(status_code=404, detail="Código inválido")
        
        cuenta_id = cuenta.id
        nombre = cuenta.nombre
        
        ya_es_miembro = db.query(Miembro).filter(Miembro.usuario_id == x_user_id, Miembro.cuenta_id == cuenta_id).first()
        if not ya_es_miembro:
            nuevo_miembro = Miembro(usuario_id=x_user_id, cuenta_id=cuenta_id)
            db.add(nuevo_miembro)
            db.commit()
            
        return {"mensaje": "Te has unido a la cuenta", "cuenta_id": cuenta_id, "nombre": nombre}
    except Exception as e:
        print(f"Error uniendo cuenta: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al unirse")
    finally:
        db.close()

@app.get("/api/saldo/{cuenta_id}")
def obtener_saldo(cuenta_id: int, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        es_miembro = db.query(Miembro).filter(Miembro.usuario_id == x_user_id, Miembro.cuenta_id == cuenta_id).first()
        if not es_miembro:
            raise HTTPException(status_code=403, detail="No tienes acceso")
        
        movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == cuenta_id).all()
        saldo = sum([m.monto if m.tipo == "ingreso" else -m.monto for m in movimientos])
        return {"saldo": saldo}
    except Exception as e:
        print(f"Error obteniendo saldo: {e}")
        raise HTTPException(status_code=500, detail="Error interno")
    finally:
        db.close()

@app.post("/api/movimiento")
def realizar_movimiento(req: MovimientoReq, tipo: str, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        es_miembro = db.query(Miembro).filter(Miembro.usuario_id == x_user_id, Miembro.cuenta_id == req.cuenta_id).first()
        if not es_miembro:
            raise HTTPException(status_code=403, detail="No tienes acceso")
        
        nuevo_mov = Movimiento(
            cuenta_id=req.cuenta_id, 
            usuario_id=x_user_id, 
            monto=req.monto, 
            tipo=tipo,
            observacion=req.observacion
        )
        db.add(nuevo_mov)
        db.commit()
        
        movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == req.cuenta_id).all()
        saldo = sum([m.monto if m.tipo == "ingreso" else -m.monto for m in movimientos])
        return {"mensaje": f"{tipo.capitalize()} registrado", "nuevo_saldo": saldo}
    except Exception as e:
        print(f"Error registrando movimiento: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno")
    finally:
        db.close()

@app.get("/api/historial/{cuenta_id}")
def obtener_historial(cuenta_id: int, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        es_miembro = db.query(Miembro).filter(Miembro.usuario_id == x_user_id, Miembro.cuenta_id == cuenta_id).first()
        if not es_miembro:
            raise HTTPException(status_code=403, detail="No tienes acceso")
        
        movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == cuenta_id).order_by(Movimiento.fecha.desc()).all()
        resultado = []
        for m in movimientos:
            u = db.query(Usuario).filter(Usuario.id == m.usuario_id).first()
            resultado.append({
                "fecha": m.fecha.strftime("%d/%m/%Y %H:%M"),
                "usuario": u.username if u else "Usuario eliminado",
                "monto": m.monto,
                "tipo": m.tipo,
                "observacion": m.observacion if m.observacion else ""
            })
        return {"historial": resultado}
    except Exception as e:
        print(f"Error obteniendo historial: {e}")
        raise HTTPException(status_code=500, detail="Error interno")
    finally:
        db.close()

@app.delete("/api/eliminar_cuenta/{cuenta_id}")
def eliminar_cuenta(cuenta_id: int, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        es_miembro = db.query(Miembro).filter(Miembro.usuario_id == x_user_id, Miembro.cuenta_id == cuenta_id).first()
        if not es_miembro:
            raise HTTPException(status_code=403, detail="No tienes acceso a esta cuenta")

        db.query(Movimiento).filter(Movimiento.cuenta_id == cuenta_id).delete()
        db.query(Miembro).filter(Miembro.cuenta_id == cuenta_id).delete()
        cuenta = db.query(Cuenta).filter(Cuenta.id == cuenta_id).first()
        if cuenta:
            db.delete(cuenta)
        
        db.commit()
        return {"mensaje": "Cuenta eliminada correctamente"}
    except Exception as e:
        print(f"Error eliminando cuenta: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al eliminar la cuenta")
    finally:
        db.close()

@app.get("/api/cuenta/{cuenta_id}/creador")
def obtener_creador(cuenta_id: int, x_user_id: int = Header(...)):
    db = SessionLocal()
    try:
        cuenta = db.query(Cuenta).filter(Cuenta.id == cuenta_id).first()
        if not cuenta:
            raise HTTPException(status_code=404, detail="Cuenta no encontrada")
        return {"creador_id": cuenta.creador_id}
    finally:
        db.close()
