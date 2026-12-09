import os
from fastapi import FastAPI, Depends, HTTPException, Header, Request, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Float, Integer, String, DateTime, Boolean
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

# --- MODELOS ACTUALIZADOS ---
class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    password = Column(String)
    cuenta_id = Column(String, nullable=True)
    es_admin = Column(Boolean, default=False) # Nuevo campo
    ultima_conexion = Column(DateTime, nullable=True) # Para saber si está online

class Movimiento(Base):
    __tablename__ = "movimientos"
    id = Column(Integer, primary_key=True, index=True)
    cuenta_id = Column(String, index=True)
    usuario_id = Column(Integer)
    monto = Column(Float)
    tipo = Column(String)
    fecha = Column(DateTime, default=datetime.datetime.utcnow)

Base.metadata.create_all(bind=engine)

# --- CREAR ADMINISTRADOR POR DEFECTO SI NO EXISTE ---
db = SessionLocal()
if not db.query(Usuario).filter(Usuario.username == "admin").first():
    # Creamos el admin con contraseña "admin123"
    admin = Usuario(username="admin", password="admin123", es_admin=True, cuenta_id="ADMIN")
    db.add(admin)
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

class MovimientoReq(BaseModel):
    monto: float

# --- AUTENTICACIÓN ---
def get_current_user(x_user_id: int = Header(None)):
    if x_user_id is None: raise HTTPException(status_code=401, detail="Falta Header x-user-id")
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.id == x_user_id).first()
    if user:
        # Actualizamos la última conexión cada vez que usan la app
        user.ultima_conexion = datetime.datetime.utcnow()
        db.commit()
    db.close()
    if not user: raise HTTPException(status_code=401, detail="Usuario no existe")
    return user

# --- PÁGINA WEB DE REGISTRO (La que ya tenías) ---
@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Finanzas Compartidas</title>
        <style>
            body { font-family: Arial, sans-serif; background-color: #f4f4f9; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
            .container { background: white; padding: 30px; border-radius: 10px; box-shadow: 0 4px 8px rgba(0,0,0,0.1); width: 300px; text-align: center; }
            input { width: 90%; padding: 10px; margin: 10px 0; border: 1px solid #ccc; border-radius: 5px; }
            button { width: 100%; padding: 10px; background-color: #28a745; color: white; border: none; border-radius: 5px; cursor: pointer; font-size: 16px; }
            button:hover { background-color: #218838; }
            .toggle { margin-top: 15px; font-size: 14px; color: #007bff; cursor: pointer; }
        </style>
    </head>
    <body>
        <div class="container">
            <h2 id="title">Registro</h2>
            <form id="form" onsubmit="handleSubmit(event)">
                <input type="text" id="username" placeholder="Usuario" required>
                <input type="password" id="password" placeholder="Contraseña" required>
                <button type="submit" id="submitBtn">Registrarse</button>
            </form>
            <div class="toggle" onclick="toggleMode()" id="toggleText">¿Ya tienes cuenta? Inicia sesión</div>
            <div id="result" style="margin-top: 15px; font-weight: bold;"></div>
        </div>
        <script>
            let isLogin = false;
            function toggleMode() {
                isLogin = !isLogin;
                document.getElementById('title').innerText = isLogin ? 'Iniciar Sesión' : 'Registro';
                document.getElementById('submitBtn').innerText = isLogin ? 'Entrar' : 'Registrarse';
                document.getElementById('toggleText').innerText = isLogin ? '¿No tienes cuenta? Regístrate' : '¿Ya tienes cuenta? Inicia sesión';
                document.getElementById('result').innerText = '';
            }
            async function handleSubmit(event) {
                event.preventDefault();
                const username = document.getElementById('username').value;
                const password = document.getElementById('password').value;
                const endpoint = isLogin ? '/api/login' : '/api/register';
                const response = await fetch(endpoint, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, password })
                });
                const data = await response.json();
                const resultDiv = document.getElementById('result');
                if (response.ok) {
                    resultDiv.style.color = 'green';
                    if (isLogin) {
                        resultDiv.innerText = `¡Bienvenido! Tu ID es: ${data.user_id}. Abre la App de Android.`;
                    } else {
                        resultDiv.innerText = `¡Registrado! Tu ID: ${data.user_id}. Tu código de cuenta: ${data.cuenta_id}.`;
                    }
                } else {
                    resultDiv.style.color = 'red';
                    resultDiv.innerText = data.detail || 'Error en el servidor';
                }
            }
        </script>
    </body>
    </html>
    """

# --- PANEL DE ADMINISTRACIÓN (NUEVO) ---
@app.get("/admin", response_class=HTMLResponse)
def admin_panel(request: Request):
    # Verificamos si el admin está logueado usando una cookie simple
    is_admin = request.cookies.get("admin_session") == "true"
    
    if not is_admin:
        # Si no está logueado, mostramos formulario de login de admin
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
    
    # Si ya está logueado, mostramos la tabla de usuarios
    db = SessionLocal()
    usuarios = db.query(Usuario).all()
    db.close()
    
    # Generar el HTML de la tabla
    filas = ""
    ahora = datetime.datetime.utcnow()
    for u in usuarios:
        # Si se conectó en los últimos 5 minutos, está "En línea"
        estado = "🔴 Desconectado"
        if u.ultima_conexion and (ahora - u.ultima_conexion).total_seconds() < 300:
            estado = "🟢 En línea"
            
        filas += f"""
        <tr>
            <td>{u.id}</td>
            <td>{u.username}</td>
            <td>{u.cuenta_id or 'Sin cuenta'}</td>
            <td>{estado}</td>
        </tr>
        """

    return f"""
    <html>
    <head>
        <title>Panel de Admin</title>
        <style>
            body {{ font-family: Arial; background: #f4f4f9; padding: 20px; }}
            table {{ width: 100%; border-collapse: collapse; background: white; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            th, td {{ padding: 12px; text-align: left; border-bottom: 1px solid #ddd; }}
            th {{ background: #333; color: white; }}
            .form-crear {{ background: white; padding: 20px; margin-bottom: 20px; border-radius: 5px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }}
            input, button {{ padding: 8px; margin-right: 10px; }}
        </style>
    </head>
    <body>
        <h1>Panel de Control</h1>
        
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
                <th>Código de Cuenta</th>
                <th>Estado</th>
            </tr>
            {filas}
        </table>
    </body>
    </html>
    """

# --- RUTAS DE ACCIÓN DEL ADMIN ---
@app.post("/admin/login")
async def admin_login(username: str = Form(...), password: str = Form(...)):
    # Verificamos las credenciales del admin (admin/admin123)
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.username == username, Usuario.password == password, Usuario.es_admin == True).first()
    db.close()
    
    if user:
        # Si es correcto, creamos la cookie y redirigimos al panel
        response = RedirectResponse(url="/admin", status_code=303)
        response.set_cookie(key="admin_session", value="true", httponly=True)
        return response
    else:
        return HTMLResponse(content="<h1>Acceso denegado</h1><a href='/admin'>Volver</a>", status_code=401)

@app.post("/admin/crear_usuario")
async def admin_crear_usuario(username: str = Form(...), password: str = Form(...)):
    db = SessionLocal()
    if db.query(Usuario).filter(Usuario.username == username).first():
        db.close()
        return HTMLResponse(content="<h1>El usuario ya existe</h1><a href='/admin'>Volver</a>")
    
    codigo = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    nuevo = Usuario(username=username, password=password, cuenta_id=codigo)
    db.add(nuevo)
    db.commit()
    db.close()
    return RedirectResponse(url="/admin", status_code=303)

# --- API ENDPOINTS (Los que usa Android) ---
@app.post("/api/register")
def register(user: UserAuth):
    db = SessionLocal()
    if db.query(Usuario).filter(Usuario.username == user.username).first():
        db.close()
        raise HTTPException(status_code=400, detail="El usuario ya existe")
    codigo_cuenta = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    new_user = Usuario(username=user.username, password=user.password, cuenta_id=codigo_cuenta)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    db.close()
    return {"mensaje": "Usuario creado", "user_id": new_user.id, "cuenta_id": codigo_cuenta}

@app.post("/api/login")
def login(user: UserAuth):
    db = SessionLocal()
    db_user = db.query(Usuario).filter(Usuario.username == user.username, Usuario.password == user.password).first()
    if db_user:
        db_user.ultima_conexion = datetime.datetime.utcnow() # Marcamos que se conectó
        db.commit()
    db.close()
    if not db_user:
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    return {"user_id": db_user.id, "cuenta_id": db_user.cuenta_id}

@app.post("/api/unirse")
def unirse_cuenta(codigo: str, current_user: Usuario = Depends(get_current_user)):
    db = SessionLocal()
    user_db = db.query(Usuario).filter(Usuario.id == current_user.id).first()
    user_db.cuenta_id = codigo.upper()
    db.commit()
    db.close()
    return {"mensaje": "Te has unido a la cuenta", "cuenta_id": codigo}

@app.get("/api/saldo")
def obtener_saldo(current_user: Usuario = Depends(get_current_user)):
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.id == current_user.id).first()
    if not user.cuenta_id:
        db.close()
        raise HTTPException(status_code=400, detail="No tienes cuenta asignada")
    movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == user.cuenta_id).all()
    saldo = sum([m.monto if m.tipo == "ingreso" else -m.monto for m in movimientos])
    db.close()
    return {"saldo": saldo}

@app.post("/api/movimiento")
def realizar_movimiento(req: MovimientoReq, tipo: str, current_user: Usuario = Depends(get_current_user)):
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.id == current_user.id).first()
    if not user.cuenta_id:
        db.close()
        raise HTTPException(status_code=400, detail="No tienes cuenta asignada")
    nuevo_mov = Movimiento(cuenta_id=user.cuenta_id, usuario_id=user.id, monto=req.monto, tipo=tipo)
    db.add(nuevo_mov)
    db.commit()
    movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == user.cuenta_id).all()
    saldo = sum([m.monto if m.tipo == "ingreso" else -m.monto for m in movimientos])
    db.close()
    return {"mensaje": f"{tipo.capitalize()} registrado", "nuevo_saldo": saldo}

@app.get("/api/historial")
def obtener_historial(current_user: Usuario = Depends(get_current_user)):
    db = SessionLocal()
    user = db.query(Usuario).filter(Usuario.id == current_user.id).first()
    if not user.cuenta_id:
        db.close()
        return {"historial": []}
    movimientos = db.query(Movimiento).filter(Movimiento.cuenta_id == user.cuenta_id).order_by(Movimiento.fecha.desc()).all()
    resultado = []
    for m in movimientos:
        u = db.query(Usuario).filter(Usuario.id == m.usuario_id).first()
        resultado.append({
            "fecha": m.fecha.strftime("%d/%m/%Y %H:%M"),
            "usuario": u.username if u else "Desconocido",
            "monto": m.monto,
            "tipo": m.tipo
        })
    db.close()
    return {"historial": resultado}
