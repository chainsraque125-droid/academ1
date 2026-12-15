from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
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

PAGINA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Calculadora de matrices</title>
<style>
  body { font-family: Arial, sans-serif; max-width: 560px; margin: 30px auto; padding: 0 15px; color: #222; }
  h1 { font-size: 26px; }
  label { display: block; margin-top: 12px; font-weight: bold; }
  input, textarea { width: 100%; padding: 8px; margin-top: 4px; box-sizing: border-box; font-size: 16px; }
  textarea { font-family: monospace; height: 90px; }
  button { padding: 10px 18px; font-size: 16px; cursor: pointer; margin: 14px 8px 0 0; }
  .tabs button { margin-top: 0; background: #eee; border: 1px solid #ccc; }
  .tabs button.activa { background: #222; color: #fff; }
  #mensaje { margin-top: 12px; min-height: 20px; }
  .error { color: #c00; } .ok { color: #070; }
  #token { font-family: monospace; font-size: 12px; background: #f3f3f3; padding: 8px; word-break: break-all; }
  #resultado { background: #f3f3f3; padding: 10px; font-size: 18px; }
  .oculto { display: none; }
</style>
</head>
<body>
<h1>Calculadora de matrices</h1>

<!-- ACCESO -->
<div id="acceso">
  <div class="tabs">
    <button id="tab-login" class="activa" onclick="modo('login')">Iniciar sesión</button>
    <button id="tab-registro" onclick="modo('registro')">Crear cuenta</button>
  </div>

  <label>Usuario</label>
  <input type="text" id="usuario" autocomplete="username">

  <label>Contraseña</label>
  <input type="password" id="password" autocomplete="current-password">

  <button id="btn-acceso" onclick="enviar()">Entrar</button>
</div>

<!-- CALCULADORA -->
<div id="calculadora" class="oculto">
  <p>Sesión iniciada como <b id="quien"></b>.</p>

  <label>Tu token de acceso (válido 2 horas)</label>
  <div id="token"></div>

  <label>Matriz A <small>(una fila por línea, números separados por espacios)</small></label>
  <textarea id="matrizA">1 2
3 4</textarea>

  <label>Matriz B</label>
  <textarea id="matrizB">5 6
7 8</textarea>

  <button onclick="multiplicar()">Calcular A x B</button>
  <button onclick="salir()">Salir</button>

  <h3>Resultado</h3>
  <pre id="resultado">Aquí aparecerá el resultado</pre>
</div>

<p id="mensaje"></p>

<script>
  var token = "";
  var modoActual = "login";
  var $ = function (id) { return document.getElementById(id); };

  function mostrar(texto, clase) {
    $("mensaje").className = clase || "error";
    $("mensaje").innerText = texto;
  }

  function modo(m) {
    modoActual = m;
    $("tab-login").className = m === "login" ? "activa" : "";
    $("tab-registro").className = m === "registro" ? "activa" : "";
    $("btn-acceso").innerText = m === "login" ? "Entrar" : "Crear cuenta";
    mostrar("");
  }

  function leerMatriz(texto) {
    var filas = texto.trim().split("\n"), matriz = [];
    for (var i = 0; i < filas.length; i++) {
      var nums = filas[i].trim().split(/\s+/), fila = [];
      for (var j = 0; j < nums.length; j++) {
        var n = Number(nums[j]);
        if (nums[j] === "" || isNaN(n)) { return null; }
        fila.push(n);
      }
      matriz.push(fila);
    }
    return matriz;
  }

  async function llamar(ruta, cuerpo, conToken) {
    var cab = { "Content-Type": "application/json" };
    if (conToken) { cab["Authorization"] = "Bearer " + token; }
    var r = await fetch(ruta, { method: "POST", headers: cab, body: JSON.stringify(cuerpo) });
    var d = await r.json();
    if (!r.ok) {
      throw new Error(typeof d.detail === "string" ? d.detail : "Revisa los datos escritos.");
    }
    return d;
  }

  async function enviar() {
    mostrar("");
    var u = $("usuario").value.trim(), p = $("password").value;
    if (!u || !p) { mostrar("Escribe usuario y contraseña."); return; }
    try {
      if (modoActual === "registro") {
        await llamar("/registro", { usuario: u, psw: p });
        mostrar("Cuenta creada. Ahora inicia sesión.", "ok");
        modo("login");
        mostrar("Cuenta creada. Ahora inicia sesión.", "ok");
        return;
      }
      var d = await llamar("/login", { usuario: u, psw: p });
      token = d.access_token;
      $("quien").innerText = u;
      $("token").innerText = token;
      $("acceso").className = "oculto";
      $("calculadora").className = "";
      $("password").value = "";
    } catch (e) {
      mostrar(e.message === "Failed to fetch" ? "No se pudo conectar. Espera 1 minuto e intenta de nuevo." : e.message);
    }
  }

  async function multiplicar() {
    mostrar("");
    var A = leerMatriz($("matrizA").value), B = leerMatriz($("matrizB").value);
    if (A === null || B === null) { mostrar("Las matrices solo pueden tener números separados por espacios."); return; }
    try {
      var d = await llamar("/multiplicar", { matriz_a: A, matriz_b: B }, true);
      var t = "Tamaño: " + d.dimensiones + "\n\n";
      for (var i = 0; i < d.resultado.length; i++) { t += d.resultado[i].join("   ") + "\n"; }
      $("resultado").innerText = t;
    } catch (e) { mostrar(e.message); }
  }

  function salir() {
    token = "";
    $("calculadora").className = "oculto";
    $("acceso").className = "";
    $("resultado").innerText = "Aquí aparecerá el resultado";
    mostrar("");
  }

  document.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && !$("acceso").classList.contains("oculto")) { enviar(); }
  });
</script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def inicio():
    return PAGINA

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

    C = [[sum(A[i][k] * B[k][j] for k in range(columnas_a)) for j in range(columnas_b)]
         for i in range(filas_a)]

    return {"dimensiones": f"{filas_a}x{columnas_b}", "resultado": C}
