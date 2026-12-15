import requests

URL = "https://probando-api-koex.onrender.com"  

# =====================================
# FUNCION PARA LEER UNA MATRIZ
# =====================================

def mensaje_error(respuesta):
    try:
        detalle = respuesta.json()["detail"]
    except Exception:
        return f"Error {respuesta.status_code}"
    return detalle if isinstance(detalle, str) else "Datos inválidos."


def leer_matriz(nombre):
    filas = int(input(f"\nFilas de la matriz {nombre}: "))
    columnas = int(input(f"Columnas de la matriz {nombre}: "))

    matriz = []
    for i in range(filas):
        while True:
            try:
                fila = [float(x) for x in input(f"  Fila {i + 1} (separa con espacios): ").split()]
                if len(fila) != columnas:
                    print(f"  Debes ingresar exactamente {columnas} números.")
                    continue
                matriz.append(fila)
                break
            except ValueError:
                print("  Solo se permiten números.")
    return matriz

# =====================================
# 1. INICIAR SESION
# =====================================

print("BIENVENIDO AL SISTEMA DE MATRICES")

usuario = input("Ingrese usuario: ")
psw = input("Contraseña: ")

respuesta = requests.post(
    f"{URL}/login",
    json={"usuario": usuario, "psw": psw},
    timeout=90
)

if respuesta.status_code != 200:
    print("Error:", mensaje_error(respuesta))
    exit()

token = respuesta.json()["access_token"]
print("\nINICIO DE SESION EXITOSO")

# =====================================
# 2. CONFIGURAR TOKEN
# =====================================

headers = {
    "Authorization": f"Bearer {token}"
}

# =====================================
# 3. MULTIPLICAR MATRICES
# =====================================

matriz_a = leer_matriz("A")
matriz_b = leer_matriz("B")

respuesta = requests.post(
    f"{URL}/multiplicar",
    headers=headers,
    json={"matriz_a": matriz_a, "matriz_b": matriz_b},
    timeout=90
)

if respuesta.status_code != 200:
    print("\nError:", mensaje_error(respuesta))
    exit()

datos = respuesta.json()

print("\nRESULTADO A x B")
print("  - Dimensiones =", datos["dimensiones"])
for fila in datos["resultado"]:
    print("   ", fila)