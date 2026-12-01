
import requests

URL = "https://useacademico-musk-brass-ps.cedar.cloud.layerbase.dev/login"

# =====================================
# 1. INICIAR SESION
# =====================================
print("BIENVENIDO AL SISTEMA")

email = input("Ingrese e-mail: ") #"ronald06agus@gmail.com"
psw = input("Contraseña: ") #"250512"

respuesta = requests.post(
    f"{URL}/login",
    json={
        "email": email,
        "psw": psw
    }
)

if respuesta.status_code != 200:
    print("Error:", respuesta.json()["detail"])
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
# 3. CONSULTAR DATOS DEL USUARIO
# =====================================

respuesta = requests.get(
    f"{URL}/mi-usuario",
    headers=headers
)

print("\nDATOS DEL USUARIO:")
print(respuesta.json())


# =====================================
# 4. CONSULTAR PROMEDIO
# =====================================

respuesta = requests.get(
    f"{URL}/mi-promedio",
    headers=headers
)

print("\nPROMEDIO DEL CURSO:")
print(f"  - Promedio = {respuesta.json()["promedio"]}")

# =====================================
# 5. CONSULTAR NOTAS
# =====================================

respuesta = requests.get(
    f"{URL}/mis-notas",
    headers=headers
)

print("\nRESUMEN DE RENDIMIENTO:")
print(f"  - Nota U-I: {respuesta.json()["U_I"]}")
print(f"  - Nota U-II: {respuesta.json()["U_II"]}")
print(f"  - Nivel: {respuesta.json()["nivel"]}")
print(f"  - Retroalimentacion: {respuesta.json()["obsv"]}")
print(f"  - Percentil: {respuesta.json()["percentil"]}")


