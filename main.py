from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
import secrets

import jwt
import mysql.connector

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# =====================================
# CONFIGURACION
# =====================================

CLAVE = os.getenv("CLAVE_SECRETA")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_NAME = os.getenv("DB_NAME")
ALGORITMO = "HS256"

if not all([CLAVE, DB_HOST, DB_USER, DB_PASSWORD, DB_NAME]):
    raise RuntimeError(
        "Faltan variables de entorno: CLAVE_SECRETA, DB_HOST, DB_USER, DB_PASSWORD y DB_NAME."
    )

app = FastAPI(title="API de Matrices")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

seguridad = HTTPBearer()

# =====================================
# BASE DE DATOS
# =====================================

def conectar():
    return mysql.connector.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        database=DB_NAME,
        connection_timeout=15,
    )


def ejecutar(sql, params=(), consulta=False):
    try:
        con = conectar()
    except mysql.connector.Error:
        raise HTTPException(503, "No se pudo conectar con la base de datos.")
    try:
        cur = con.cursor()
        cur.execute(sql, params)
        if consulta:
            return cur.fetchone()
        con.commit()
    except mysql.connector.Error:
        raise HTTPException(500, "Error en la base de datos.")
    finally:
        con.close()


def crear_tabla():
    ejecutar(
        """
        CREATE TABLE IF NOT EXISTS usuarios_api (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usuario VARCHAR(50) NOT NULL UNIQUE,
            sal VARCHAR(64) NOT NULL,
            clave_hash VARCHAR(128) NOT NULL
        )
        """
    )


def hashear(psw, sal):
    return hashlib.scrypt(psw.encode(), salt=bytes.fromhex(sal), n=2**14, r=8, p=1).hex()


@app.on_event("startup")
def al_iniciar():
    try:
        crear_tabla()
    except Exception as e:
        print("Aviso: no se pudo preparar la tabla:", e)

# =====================================
# MODELOS
# =====================================

class Login(BaseModel):
    usuario: str
    psw: str


class MatricesInput(BaseModel):
    matriz_a: list[list[float]]
    matriz_b: list[list[float]]

# =====================================
# RUTAS BASICAS
# =====================================

@app.get("/")
def inicio():
    return {"mensaje": "API de matrices funcionando. Documentacion en /docs"}

# =====================================
# REGISTRO Y LOGIN
# =====================================

@app.post("/registro")
def registro(datos: Login):
    if len(datos.usuario) < 3 or len(datos.psw) < 6:
        raise HTTPException(400, "Usuario minimo 3 caracteres y contraseña minimo 6.")
    existe = ejecutar("SELECT id FROM usuarios_api WHERE usuario=%s", (datos.usuario,), consulta=True)
    if existe:
        raise HTTPException(409, "Ese usuario ya existe.")
    sal = secrets.token_hex(16)
    ejecutar(
        "INSERT INTO usuarios_api (usuario, sal, clave_hash) VALUES (%s, %s, %s)",
        (datos.usuario, sal, hashear(datos.psw, sal)),
    )
    return {"mensaje": "Usuario creado"}


@app.post("/login")
def login(datos: Login):
    fila = ejecutar(
        "SELECT sal, clave_hash FROM usuarios_api WHERE usuario=%s",
        (datos.usuario,),
        consulta=True,
    )
    if not fila or not hmac.compare_digest(hashear(datos.psw, fila[0]), fila[1]):
        raise HTTPException(401, "Usuario o contraseña incorrectos")

    token = jwt.encode(
        {"sub": datos.usuario, "exp": datetime.now(timezone.utc) + timedelta(hours=2)},
        CLAVE,
        algorithm=ALGORITMO,
    )
    return {"access_token": token, "token_type": "bearer"}


def verificar_token(credenciales: HTTPAuthorizationCredentials = Depends(seguridad)):
    try:
        datos = jwt.decode(credenciales.credentials, CLAVE, algorithms=[ALGORITMO])
        return datos["sub"]
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Token inválido o vencido")

# =====================================
# MULTIPLICAR MATRICES
# =====================================

@app.post("/multiplicar")
def multiplicar_matrices(datos: MatricesInput, usuario: str = Depends(verificar_token)):
    A, B = datos.matriz_a, datos.matriz_b

    if not A or not B or not A[0] or not B[0]:
        raise HTTPException(400, "Las matrices no pueden estar vacías.")

    filas_a, columnas_a = len(A), len(A[0])
    filas_b, columnas_b = len(B), len(B[0])

    if any(len(f) != columnas_a for f in A) or any(len(f) != columnas_b for f in B):
        raise HTTPException(400, "Todas las filas de cada matriz deben tener el mismo tamaño.")

    if columnas_a != filas_b:
        raise HTTPException(
            400,
            f"Matrices incompatibles: A es {filas_a}x{columnas_a} y B es {filas_b}x{columnas_b}.",
        )

    C = [[sum(A[i][k] * B[k][j] for k in range(columnas_a)) for j in range(columnas_b)]
         for i in range(filas_a)]

    return {"dimensiones": f"{filas_a}x{columnas_b}", "resultado": C}
