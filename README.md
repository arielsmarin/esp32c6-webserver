# esp32c6-webserver

Mini servidor web em MicroPython para o ESP32-C6, com scan/auditoria
passiva de Wi-Fi. Documentação completa do processo (comandos, flags,
erros e correções) em [`docs/relatorio-esp32.md`](docs/relatorio-esp32.md).

## Estrutura

```
scripts/
  wifi_scan.py           # Escaneia redes Wi-Fi visiveis e lista por sinal
  wifi_audit.py          # Auditoria passiva de uma rede especifica (SSID fixo no arquivo)
  webserver_ap.py         # Servidor HTTP em modo Access Point (ESP32 cria sua propria rede)
  webserver_sta.py        # Servidor HTTP conectado a uma rede Wi-Fi existente (modo estacao)
  wifi_config.example.py  # Modelo de credenciais -- copie para wifi_config.py e preencha
docs/
  relatorio-esp32.md      # Relatorio tecnico detalhado (worked examples)
```

`wifi_config.py` **não é versionado** (está no `.gitignore`) porque
`webserver_sta.py` importa suas credenciais de lá — evita commitar senha
de Wi-Fi real no histórico do git.

## Pré-requisitos (no PC)

```powershell
python -m pip install pyserial esptool mpremote
```

## Gravar o firmware MicroPython

```powershell
python -m esptool --port COM5 erase-flash
python -m esptool --port COM5 --baud 460800 write-flash 0x0 ESP32_GENERIC_C6-vX.Y.Z.bin
```

(baixe o `.bin` da placa certa em https://micropython.org/download/ — para
ESP32-C6 é a build `ESP32_GENERIC_C6`).

## Rodar sem gravar (teste)

```powershell
python -m mpremote connect COM5 run scripts/webserver_ap.py
```

## Gravar para iniciar sozinho ao ligar

```powershell
python -m mpremote connect COM5 fs cp scripts/webserver_ap.py :main.py
python -m mpremote connect COM5 reset
```

Para usar a versão que conecta na sua rede de casa:

1. Copie `scripts/wifi_config.example.py` para `scripts/wifi_config.py` e
   preencha `WIFI_SSID`/`WIFI_PASSWORD`.
2. Copie os dois arquivos para a placa (o `webserver_sta.py` faz
   `from wifi_config import ...`, então ambos precisam estar na flash):

```powershell
python -m mpremote connect COM5 fs cp scripts/wifi_config.py :wifi_config.py
python -m mpremote connect COM5 fs cp scripts/webserver_sta.py :main.py
python -m mpremote connect COM5 reset
```

## Hardware usado

- ESP32-C6 (chip USB-serial CH343, `VID_1A86&PID_55D3`)
- LED RGB onboard endereçável (WS2812) no GPIO8, controlado via `neopixel`
