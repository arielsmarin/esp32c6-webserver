import network
import socket
import time
import machine
import gc
from wifi_config import WIFI_SSID, WIFI_PASSWORD

ap = network.WLAN(network.AP_IF)
ap.active(False)

sta = network.WLAN(network.STA_IF)
sta.active(True)

if not sta.isconnected():
    print(f"Conectando em {WIFI_SSID}...")
    sta.connect(WIFI_SSID, WIFI_PASSWORD)
    timeout = 20
    start = time.time()
    while not sta.isconnected() and (time.time() - start) < timeout:
        time.sleep(0.5)

if sta.isconnected():
    ip = sta.ifconfig()[0]
    print(f"Conectado! IP: {ip}")
    print(f"Acesse: http://{ip}/")
else:
    print("Falha ao conectar no Wi-Fi. Verifique SSID/senha.")
    raise SystemExit

try:
    import neopixel
    np = neopixel.NeoPixel(machine.Pin(8), 1)
    led_available = True
except Exception as e:
    led_available = False
    print("LED RGB nao disponivel:", e)

led_state = False

def set_led(on):
    global led_state
    if not led_available:
        return
    led_state = on
    np[0] = (0, 20, 0) if on else (0, 0, 0)
    np.write()

def page(request_count):
    led_html = ""
    if led_available:
        estado = "ligado" if led_state else "desligado"
        led_html = f"""
        <p>LED onboard: <b>{estado}</b></p>
        <a href="/led/on"><button>Ligar LED</button></a>
        <a href="/led/off"><button>Desligar LED</button></a>
        """
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>ESP32-C6</title></head>
<body style="font-family:sans-serif;text-align:center;margin-top:40px">
<h1>Servidor ESP32-C6 (MicroPython)</h1>
<p>Requisicoes atendidas: {request_count}</p>
<p>Memoria livre: {gc.mem_free()} bytes</p>
{led_html}
</body></html>"""

addr = socket.getaddrinfo("0.0.0.0", 80)[0][-1]
s = socket.socket()
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(addr)
s.listen(2)
print("Servidor HTTP escutando na porta 80")

request_count = 0

while True:
    cl, cl_addr = s.accept()
    try:
        request_line = cl.recv(1024)
        request_str = request_line.decode('utf-8', 'ignore')
        path = request_str.split(' ')[1] if ' ' in request_str else '/'

        if path == '/led/on':
            set_led(True)
        elif path == '/led/off':
            set_led(False)

        request_count += 1
        body = page(request_count)
        response = "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n\r\n" + body
        cl.send(response)
    except Exception as e:
        print("Erro:", e)
    finally:
        cl.close()
