
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
import hmac
import jwt
import os

# =====================================
# CONFIGURACION
# =====================================

load_dotenv()

app = FastAPI(title="API de Matrices")

CLAVE = os.getenv("CLAVE_SECRETA")
USUARIO = os.getenv("API_USUARIO")
PASSWORD = os.getenv("API_PASSWORD")
ALGORITMO = "HS256"

if not (CLAVE and USUARIO and PASSWORD):
    raise RuntimeError(
        "Faltan variables de entorno: CLAVE_SECRETA, API_USUARIO y API_PASSWORD."
    )

# Permite que index.html (abierto desde otro origen) llame a la API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

seguridad = HTTPBearer()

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
# LOGIN: GENERAR TOKEN
# =====================================

@app.post("/login")
def login(datos: Login):

    usuario_ok = hmac.compare_digest(datos.usuario.encode("utf-8"), USUARIO.encode("utf-8"))
    password_ok = hmac.compare_digest(datos.psw.encode("utf-8"), PASSWORD.encode("utf-8"))

    if not (usuario_ok and password_ok):
        raise HTTPException(
            status_code=401,
            detail="Usuario o contraseña incorrectos"
        )

    token = jwt.encode(
        {
            "sub": datos.usuario,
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
# ENDPOINT: MULTIPLICAR MATRICES
# =====================================

@app.post("/multiplicar")
def multiplicar_matrices(
    datos: MatricesInput,
    usuario: str = Depends(verificar_token)
):
    A = datos.matriz_a
    B = datos.matriz_b

    if not A or not B or not A[0] or not B[0]:
        raise HTTPException(400, "Las matrices no pueden estar vacías.")

    filas_a, columnas_a = len(A), len(A[0])
    filas_b, columnas_b = len(B), len(B[0])

    if any(len(f) != columnas_a for f in A) or any(len(f) != columnas_b for f in B):
        raise HTTPException(400, "Todas las filas de cada matriz deben tener el mismo tamaño.")

    if columnas_a != filas_b:
        raise HTTPException(
            400,
            f"Matrices incompatibles: A es {filas_a}x{columnas_a} y B es {filas_b}x{columnas_b}."
        )

    C = [[0 for _ in range(columnas_b)] for _ in range(filas_a)]

    for i in range(filas_a):
        for j in range(columnas_b):
            for k in range(columnas_a):
                C[i][j] += A[i][k] * B[k][j]

    return {
        "dimensiones": f"{filas_a}x{columnas_b}",
        "resultado": C
    }