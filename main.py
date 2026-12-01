
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
import pymysql
import jwt
import os

# =====================================
# CONFIGURACION
# =====================================

load_dotenv()

app = FastAPI(title="API Estadística Aplicada")

CLAVE = os.getenv("CLAVE_SECRETA")
ALGORITMO = "HS256"

seguridad = HTTPBearer()

# =====================================
# CONEXION A MYSQL
# =====================================

def conectar():
    return pymysql.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        cursorclass=pymysql.cursors.DictCursor
    )

# =====================================
# MODELO PARA LOGIN
# =====================================

class Login(BaseModel):
    email: str
    psw: str

# =====================================
# LOGIN: GENERAR TOKEN
# =====================================

@app.post("/login")
def login(datos: Login):

    conexion = conectar()
    cursor = conexion.cursor()

    sql = """
        SELECT id, email, Apellidos, Nombres
        FROM usuario
        WHERE email = %s AND psw = SHA2(%s, 256)
    """

    cursor.execute(sql, (datos.email, datos.psw))
    usuario = cursor.fetchone()

    cursor.close()
    conexion.close()

    if not usuario:
        raise HTTPException(
            status_code=401,
            detail="Correo o contraseña incorrectos"
        )

    token = jwt.encode(
        {
            "sub": usuario["email"],
            "exp": datetime.now(timezone.utc) + timedelta(hours=2)
        },
        CLAVE,
        algorithm=ALGORITMO
    )

    return {
        "access_token": token,
        "token_type": "bearer"
    }

# =====================================
# VERIFICAR TOKEN
# =====================================

def verificar_token(
    credenciales: HTTPAuthorizationCredentials = Depends(seguridad)
):

    try:
        datos = jwt.decode(
            credenciales.credentials,
            CLAVE,
            algorithms=[ALGORITMO]
        )

        return datos["sub"]

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=401,
            detail="Token inválido o vencido"
        )

# =====================================
# ENDPOINT 1: CONSULTAR PROMEDIO
# =====================================

@app.get("/mi-promedio")
def consultar_promedio(email: str = Depends(verificar_token)):

    conexion = conectar()
    cursor = conexion.cursor()

    sql = """
        SELECT
            ROUND((r.nota1 + r.nota2) / 2, 2) AS promedio
        FROM usuario u
        INNER JOIN resultados r ON u.id = r.id
        WHERE u.email = %s
    """

    cursor.execute(sql, (email,))
    resultado = cursor.fetchone()

    cursor.close()
    conexion.close()

    if not resultado:
        raise HTTPException(404, "No existen resultados")

    return resultado

# =====================================
# ENDPOINT 2: CONSULTAR NOTAS
# =====================================

@app.get("/mis-notas")
def consultar_notas(email: str = Depends(verificar_token)):

    conexion = conectar()
    cursor = conexion.cursor()

    sql = """
        SELECT
            r.nota1 AS U_I,
            r.nota2 AS U_II,
            r.nivel,
            r.obsv,
            r.percentil
        FROM usuario u
        INNER JOIN resultados r ON u.id = r.id
        WHERE u.email = %s
    """

    cursor.execute(sql, (email,))
    resultado = cursor.fetchone()

    cursor.close()
    conexion.close()

    if not resultado:
        raise HTTPException(404, "No existen resultados")

    return resultado

# =====================================
# ENDPOINT 3: DATOS DEL USUARIO
# =====================================

@app.get("/mi-usuario")
def consultar_usuario(email: str = Depends(verificar_token)):

    conexion = conectar()
    cursor = conexion.cursor()

    sql = """
        SELECT
            id,
            email,
            Apellidos,
            Nombres
        FROM usuario
        WHERE email = %s
    """

    cursor.execute(sql, (email,))
    usuario = cursor.fetchone()

    cursor.close()
    conexion.close()

    if not usuario:
        raise HTTPException(404, "Usuario no encontrado")

    return usuario
