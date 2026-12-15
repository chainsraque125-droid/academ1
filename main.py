rom datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import hmac
import os

import jwt
import mysql.connector
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# =====================================
# CONFIGURACION (variables de entorno)
# =====================================

VARIABLES = ["CLAVE_SECRETA", "DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME"]
faltan = [nombre for nombre in VARIABLES if not os.getenv(nombre)]
if faltan:
    raise RuntimeError("Faltan variables de entorno: " + ", ".join(faltan))

CLAVE = os.getenv("CLAVE_SECRETA")
ALGORITMO = "HS256"
HORAS_TOKEN = 2

DB = {
    "host": os.getenv("DB_HOST"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME"),
}

RAIZ = Path(__file__).resolve().parent

app = FastAPI(
    title="API de Matrices",
    description="Multiplicación de matrices con autenticación JWT y base de datos MySQL remota.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# =====================================
# BASE DE DATOS
# =====================================

def conectar():
    try:
        return mysql.connector.connect(**DB, connection_timeout=15)
    except mysql.connector.Error:
        raise HTTPException(status_code=503, detail="No se pudo conectar con la base de datos.")


def consultar_uno(sql, params=()):
    """Devuelve la primera fila del resultado (o None)."""
    con = conectar()
    try:
        cur = con.cursor()
        cur.execute(sql, params)
        return cur.fetchone()
    except mysql.connector.Error:
        raise HTTPException(status_code=500, detail="Error en la base de datos.")
    finally:
        con.close()


def ejecutar(sql, params=()):
    """Ejecuta un INSERT y guarda los cambios."""
    con = conectar()
    try:
        cur = con.cursor()
        cur.execute(sql, params)
        con.commit()
    except mysql.connector.Error:
        raise HTTPException(status_code=500, detail="Error en la base de datos.")
    finally:
        con.close()

# =====================================
# MODELOS (validación con Pydantic)
# =====================================

class LoginIn(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    psw: str = Field(min_length=1, max_length=100)


class RegistroIn(BaseModel):
    usuario: str = Field(min_length=3, max_length=50)
    psw: str = Field(min_length=6, max_length=100)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UsuarioOut(BaseModel):
    id: int
    username: str


class MatricesIn(BaseModel):
    matriz_a: list[list[float]]
    matriz_b: list[list[float]]

    @model_validator(mode="after")
    def validar_matrices(self):
        for nombre, m in (("A", self.matriz_a), ("B", self.matriz_b)):
            if not m or not m[0]:
                raise ValueError(f"La matriz {nombre} no puede estar vacía.")
            if any(len(fila) != len(m[0]) for fila in m):
                raise ValueError(f"Todas las filas de la matriz {nombre} deben tener el mismo tamaño.")

        filas_a, cols_a = len(self.matriz_a), len(self.matriz_a[0])
        filas_b, cols_b = len(self.matriz_b), len(self.matriz_b[0])
        if cols_a != filas_b:
            raise ValueError(
                f"Matrices incompatibles: A es {filas_a}x{cols_a} y B es {filas_b}x{cols_b} "
                f"(las columnas de A deben ser iguales a las filas de B)."
            )
        return self


class ResultadoOut(BaseModel):
    dimensiones: str
    resultado: list[list[float]]

# =====================================
# SEGURIDAD (hash de contraseñas y JWT)
# =====================================

bearer = HTTPBearer(auto_error=False)

# El algoritmo se elige según el largo del hash hexadecimal guardado en la base
ALGORITMOS_HASH = {32: "md5", 40: "sha1", 64: "sha256", 128: "sha512"}


def hashear_password(psw, largo=64):
    nombre = ALGORITMOS_HASH.get(largo, "sha256")
    return hashlib.new(nombre, psw.encode("utf-8")).hexdigest()


def password_correcta(psw, hash_guardado):
    guardado = (hash_guardado or "").strip().lower()
    if not guardado:
        return False
    return hmac.compare_digest(hashear_password(psw, len(guardado)), guardado)


def crear_token(usuario):
    datos = {"sub": usuario, "exp": datetime.now(timezone.utc) + timedelta(hours=HORAS_TOKEN)}
    return jwt.encode(datos, CLAVE, algorithm=ALGORITMO)


def usuario_actual(credenciales: HTTPAuthorizationCredentials = Depends(bearer)):
    """Dependencia: exige un token válido y devuelve el nombre de usuario."""
    if credenciales is None:
        raise HTTPException(status_code=401, detail="Falta el token. Inicia sesión en /login.")
    try:
        datos = jwt.decode(credenciales.credentials, CLAVE, algorithms=[ALGORITMO])
        return datos["sub"]
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido o vencido.")

# =====================================
# LOGICA: MULTIPLICAR MATRICES
# =====================================

def multiplicar(a, b):
    """Multiplica dos matrices ya validadas (columnas de A == filas de B)."""
    filas_a, columnas_a, columnas_b = len(a), len(a[0]), len(b[0])
    return [
        [sum(a[i][k] * b[k][j] for k in range(columnas_a)) for j in range(columnas_b)]
        for i in range(filas_a)
    ]

# =====================================
# MANEJO DE ERRORES DE VALIDACION
# =====================================

@app.exception_handler(RequestValidationError)
async def errores_de_validacion(request: Request, exc: RequestValidationError):
    """Convierte los errores de Pydantic en un mensaje claro (HTTP 422)."""
    mensajes = []
    for error in exc.errors():
        texto = error["msg"]
        if error["type"] == "value_error":
            mensajes.append(texto.removeprefix("Value error, "))
        else:
            campo = ".".join(str(parte) for parte in error["loc"] if parte != "body")
            mensajes.append(f"{campo}: {texto}")
    return JSONResponse(status_code=422, content={"detail": " | ".join(mensajes)})

# =====================================
# RUTAS
# =====================================

@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(RAIZ / "index.html")


@app.post("/login", response_model=TokenOut, tags=["Autenticación"])
def login(datos: LoginIn):
    fila = consultar_uno("SELECT psw_hash FROM usuarios WHERE usuario = %s", (datos.usuario,))
    if not fila or not password_correcta(datos.psw, fila[0]):
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")
    return TokenOut(access_token=crear_token(datos.usuario))


@app.post("/registro", status_code=201, tags=["Autenticación"])
def registro(datos: RegistroIn):
    if consultar_uno("SELECT id FROM usuarios WHERE usuario = %s", (datos.usuario,)):
        raise HTTPException(status_code=409, detail="Ese usuario ya existe.")
    ejecutar(
        "INSERT INTO usuarios (usuario, psw_hash) VALUES (%s, %s)",
        (datos.usuario, hashear_password(datos.psw)),
    )
    return {"mensaje": "Usuario creado."}


@app.post("/multiplica", response_model=ResultadoOut, tags=["Matrices"])
def multiplica(datos: MatricesIn, usuario: str = Depends(usuario_actual)):
    resultado = multiplicar(datos.matriz_a, datos.matriz_b)
    return ResultadoOut(dimensiones=f"{len(resultado)}x{len(resultado[0])}", resultado=resultado)


@app.get("/credenciales", response_model=UsuarioOut, tags=["Usuario"])
def credenciales(usuario: str = Depends(usuario_actual)):
    fila = consultar_uno("SELECT id, usuario FROM usuarios WHERE usuario = %s", (usuario,))
    if not fila:
        raise HTTPException(status_code=401, detail="El usuario del token ya no existe.")
    return UsuarioOut(id=fila[0], username=fila[1])
