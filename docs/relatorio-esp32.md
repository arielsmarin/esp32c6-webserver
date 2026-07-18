# Relatório técnico: do zero ao servidor web no ESP32-C6

**Metodologia:** *worked examples*. Cada comando ou trecho de código real é
precedido de (1) o objetivo, (2) um exemplo fictício e simplificado que
introduz a sintaxe, e (3) o comando/código real efetivamente executado, com
explicação de cada opção, argumento e operador.

**Ambiente:** Windows 10, PowerShell 7+ como shell principal, Python 3.14
já instalado, placa ESP32-C6 conectada via USB (chip serial CH343).

---

## 1. Introdução

O objetivo era: (a) detectar a porta serial USB onde o ESP32 estava
conectado, (b) confirmar comunicação com o chip, (c) gravar o firmware
MicroPython, (d) escrever e rodar scripts de scan/auditoria de Wi-Fi, e
(e) construir um mini servidor HTTP rodando na placa — primeiro como
Access Point isolado, depois conectado à rede de casa.

Convenção usada no relatório: blocos marcados `powershell` rodaram no
PowerShell do Windows; blocos `bash` rodaram no Git Bash (ambiente POSIX);
blocos `python` são conteúdo de arquivos `.py` gravados na placa ou usados
localmente.

---

## 2. Descoberta da porta USB/serial

**Objetivo:** descobrir em qual porta COM o Windows enxerga o adaptador
USB-serial do ESP32.

**Exemplo fictício (mais simples, sem filtro):**

```powershell
Get-CimInstance -ClassName Win32_PnPEntity
```

Isso já lista *todos* os dispositivos Plug and Play do sistema (impressoras,
placas de som, controladores USB, etc.) — informação demais para achar uma
porta COM específica. Por isso o comando real usa filtro (`Where-Object`) e
seleção de campos (`Select-Object`).

**Comando real:**

```powershell
Get-CimInstance -ClassName Win32_PnPEntity | Where-Object { $_.Name -match 'COM\d+' } | Select-Object Name, DeviceID, Status | Format-List
```

| Parte | O que faz |
|---|---|
| `Get-CimInstance -ClassName Win32_PnPEntity` | Consulta o WMI/CIM por todas as entidades Plug and Play conhecidas pelo Windows. |
| `\|` (pipe) | Encaminha os objetos retornados por `Get-CimInstance` como entrada do próximo cmdlet, um por um. Diferente do pipe do bash, no PowerShell trafegam **objetos** (com propriedades), não texto. |
| `Where-Object { $_.Name -match 'COM\d+' }` | Filtra, mantendo só objetos cujo `.Name` bate com a regex `COM\d+` (a letra "COM" seguida de um ou mais dígitos — ou seja, qualquer porta serial). `$_` é o objeto atual no pipeline. |
| `Select-Object Name, DeviceID, Status` | Reduz cada objeto a só essas três propriedades, descartando o resto. |
| `Format-List` | Formata a saída como lista vertical (`Propriedade : valor`), melhor para textos longos como `DeviceID`, em vez de tabela. |

**Saída obtida:**

```
Name     : Porta de comunicação (COM1)
DeviceID : ACPI\PNP0501\0
Status   : OK

Name     : USB-Enhanced-SERIAL CH343 (COM5)
DeviceID : USB\VID_1A86&PID_55D3\5909049135
Status   : OK
```

**Interpretação:** COM1 é a porta serial interna da placa-mãe (`ACPI\...`),
não um dispositivo USB. COM5 é um chip **CH343** (variante do CH340, comum
em placas ESP32/ESP8266 para conversão USB↔serial) com `VID_1A86` — logo, é
o ESP32.

---

## 3. Verificar se há Python/pip disponíveis

**Objetivo:** confirmar que existe um interpretador Python utilizável antes
de tentar instalar ferramentas.

**Exemplo fictício:** procurar por um executável qualquer chamado `foo`:

```powershell
Get-Command foo -ErrorAction SilentlyContinue
```

Isso retorna vazio/nulo se `foo` não existir no PATH, sem lançar erro na
tela (por causa de `-ErrorAction SilentlyContinue`).

**Comando real:**

```powershell
$python = Get-Command python -ErrorAction SilentlyContinue
$py = Get-Command py -ErrorAction SilentlyContinue
Write-Output "python: $($python.Source)"
Write-Output "py: $($py.Source)"
if ($python -or $py) {
  $exe = if ($python) { "python" } else { "py" }
  & $exe --version
  & $exe -m pip --version
}
```

| Parte | O que faz |
|---|---|
| `Get-Command python -ErrorAction SilentlyContinue` | Procura o executável `python` no PATH; se não achar, não gera erro (`SilentlyContinue`) — só retorna `$null`. |
| `$($python.Source)` | Interpolação de expressão dentro de string: acessa a propriedade `.Source` (caminho completo do executável) de dentro de `"..."`. |
| `if ($python -or $py) { ... }` | Só executa o bloco se pelo menos um dos dois (`python` ou o launcher `py`) foi encontrado. |
| `& $exe --version` | O operador `&` ("call operator") é necessário no PowerShell para executar um comando cujo nome está guardado numa variável/string, em vez de ser digitado literalmente. |
| `-m pip --version` | Roda o módulo `pip` como script (`-m`) usando esse mesmo interpretador Python, garantindo que é o `pip` certo (evita ambiguidade se houver múltiplos Pythons instalados). |

**Saída obtida:**

```
python: C:\Python314\python.exe
py: C:\Windows\py.exe
Python 3.14.2
pip 26.1.1 from C:\Users\ARIEL-PC\AppData\Roaming\Python\Python314\site-packages\pip (python 3.14)
```

Python 3.14 e pip 26.1.1 disponíveis — segue-se sem precisar instalar Python.

---

## 4. Instalação das ferramentas (`pyserial`, `esptool`, `mpremote`)

**Por que cada pacote:**

- **`pyserial`** — biblioteca de baixo nível para abrir/ler/escrever portas
  seriais (COM) a partir do Python. É pré-requisito de `esptool` e `mpremote`.
- **`esptool`** — utilitário oficial da Espressif para conversar com o
  bootloader ROM do chip: identificar o chip, apagar flash, gravar firmware.
- **`mpremote`** — ferramenta oficial do projeto MicroPython para abrir um
  REPL remoto, copiar arquivos de/para o sistema de arquivos da placa, e
  rodar scripts sem gravá-los permanentemente.

**Exemplo fictício** (instalando um pacote genérico chamado `pacote-exemplo`):

```powershell
python -m pip install pacote-exemplo
```

**Comandos reais:**

```powershell
python -m pip install --quiet pyserial esptool
python -m pip show esptool pyserial
```

```powershell
python -m pip install --quiet mpremote
```

| Parte | O que faz |
|---|---|
| `python -m pip install` | Roda o módulo `pip` (via `-m`, associado a esse Python específico) no modo `install`. |
| `--quiet` | Reduz a verbosidade da saída (omite parte do log de resolução de dependências). |
| `pyserial esptool` | Dois pacotes na mesma chamada — pip resolve e instala ambos. |
| `python -m pip show <pacote>` | Exibe metadados do pacote já instalado: versão, autor, localização em disco, dependências (`Requires`) e quem depende dele (`Required-by`). |

**Saída relevante:**

```
Name: esptool
Version: 5.3.1
...
Name: pyserial
Version: 3.5
...
```

**Observação sobre PATH:** a instalação avisou que os executáveis
(`esptool.exe`, `mpremote.exe`, `pyserial-miniterm.exe` etc.) foram
colocados em `...\AppData\Roaming\Python\Python314\Scripts`, pasta que
**não está no PATH** do sistema. Em vez de alterar o PATH (mudança
persistente e fora do escopo pedido), optou-se por sempre invocar essas
ferramentas como **módulo Python**, que não depende do PATH:

```powershell
python -m esptool ...
python -m mpremote ...
```

Esse padrão (`python -m <ferramenta>` em vez de `<ferramenta>.exe`
diretamente) é usado em todo o resto do relatório.

---

## 5. Identificação do chip com `esptool`

**Objetivo:** confirmar que o esptool consegue falar com o bootloader ROM
do ESP32 pela COM5, e descobrir qual variante de chip é.

**Exemplo fictício** (sintaxe genérica do esptool):

```powershell
python -m esptool --port COM7 --baud 115200 chip-id
```

**Comando real:**

```powershell
python -m esptool --port COM5 chip_id
```

| Parte | O que faz |
|---|---|
| `--port COM5` | Especifica a porta serial a usar (sem essa flag, o esptool tenta autodetectar, o que é mais lento e menos confiável). |
| `chip_id` | Subcomando que consulta o ID do chip. *(O próprio esptool avisou que esse subcomando está depreciado em favor de `chip-id` com hífen — mesma função, nomenclatura nova.)* |

**Saída obtida (resumo):**

```
Detecting chip type... ESP32-C6
Connected to ESP32-C6 on COM5:
Chip type:          ESP32-C6 (QFN40) (revision v0.0)
Features:           Wi-Fi 6, BT 5 (LE), IEEE802.15.4, Single Core + LP Core, 160MHz, Unknown Embedded Flash
Crystal frequency:  40MHz
MAC:                40:4c:ca:ff:fe:55:43:10
...
Uploading stub flasher...
Running stub flasher...
Stub flasher running.
```

**Interpretação:**
- O esptool primeiro conversa com o **bootloader ROM** (fixo, gravado de
  fábrica) para identificar o chip.
- Depois envia um **"stub flasher"** — um programinha temporário carregado
  na RAM do chip — porque o stub é mais rápido e confiável para operações
  de leitura/escrita de flash do que o bootloader ROM puro.
- Confirmado: **ESP32-C6**, com Wi-Fi 6, Bluetooth 5 LE e rádio IEEE 802.15.4
  (usado por Zigbee/Thread), MAC `40:4c:ca:55:43:10`.

---

## 6. Download do firmware MicroPython

**Objetivo:** obter o `.bin` oficial do MicroPython para a placa
`ESP32_GENERIC_C6`.

Primeiro, a página oficial de downloads (`micropython.org/download/ESP32_GENERIC_C6/`)
foi consultada para descobrir o nome exato e a versão do arquivo mais
recente, retornando:

```
Filename: ESP32_GENERIC_C6-20260406-v1.28.0.bin
Version: v1.28.0
```

**Exemplo fictício de download com curl:**

```bash
curl -o arquivo.txt https://exemplo.com/arquivo.txt
```

Esse comando funciona apenas se a URL responder diretamente com o
conteúdo — se houver um redirecionamento HTTP (302/301), o `curl` por
padrão **não o segue** e salvaria a página de redirecionamento em vez do
arquivo real.

**Comando real:**

```bash
mkdir -p "/c/Users/ARIEL-PC/AppData/Local/Temp/claude/.../scratchpad" && curl -L -o "/c/Users/ARIEL-PC/AppData/Local/Temp/claude/.../scratchpad/ESP32_GENERIC_C6-v1.28.0.bin" "https://micropython.org/resources/firmware/ESP32_GENERIC_C6-20260406-v1.28.0.bin" && ls -la "/c/Users/ARIEL-PC/AppData/Local/Temp/claude/.../scratchpad/"
```

| Parte | O que faz |
|---|---|
| `mkdir -p <pasta>` | Cria a pasta de destino; `-p` evita erro se ela já existir e cria pastas-pai intermediárias que faltarem. |
| `&&` | Operador de encadeamento condicional: só executa o próximo comando **se o anterior terminou com sucesso** (código de saída 0). Diferente de `;`, que executaria o próximo comando de qualquer forma, mesmo se o anterior falhasse. Aqui isso evita tentar baixar para uma pasta que não foi criada, ou listar um arquivo que não foi baixado. |
| `curl -L -o <destino> <url>` | `-L` ("Location") faz o curl **seguir redirecionamentos HTTP**; `-o <arquivo>` grava a resposta nesse arquivo em vez de imprimir no terminal (stdout). |
| `ls -la <pasta>` | Lista o conteúdo da pasta em formato longo (`-l`, com permissões/tamanho/data) incluindo arquivos ocultos (`-a`), usada aqui só para confirmar visualmente que o arquivo baixado existe e tem tamanho > 0. |

**Saída obtida:** arquivo `ESP32_GENERIC_C6-v1.28.0.bin` de 1.932.288 bytes
(~1,9 MB) confirmado na pasta.

---

## 7. Apagar e gravar a flash

### 7.1 Apagar a flash

**Por que apagar antes de gravar:** a flash pode conter dados de um
firmware anterior (parâmetros de Wi-Fi salvos, partições antigas, etc.)
que poderiam conflitar com o novo firmware. Um `erase-flash` garante um
estado limpo e conhecido.

**Exemplo fictício:**

```powershell
python -m esptool --port COM7 erase-flash
```

**Comando real:**

```powershell
python -m esptool --port COM5 erase-flash
```

**Saída obtida:**

```
Erasing flash memory (this may take a while)...
Flash memory erased successfully in 1.1 seconds.
```

### 7.2 Gravar o firmware

**Exemplo fictício** (gravando um arquivo genérico no endereço 0):

```powershell
python -m esptool --port COM7 write-flash 0x0 meu_firmware.bin
```

**Comando real:**

```powershell
python -m esptool --port COM5 --baud 460800 write-flash 0x0 "C:\Users\ARIEL-PC\AppData\Local\Temp\claude\...\scratchpad\ESP32_GENERIC_C6-v1.28.0.bin"
```

| Parte | O que faz |
|---|---|
| `--baud 460800` | Define a velocidade de transmissão serial usada **depois** do handshake inicial (que sempre começa devagar). Uma taxa mais alta acelera a gravação de ~2 MB de firmware. |
| `write-flash` | Subcomando que grava dados brutos na memória flash do chip. |
| `0x0` | Endereço de memória (em hexadecimal) onde a gravação começa. `0x0` é o início absoluto da flash, onde o MicroPython espera encontrar o bootloader combinado + firmware nessa build "genérica" (a `.bin` de download já inclui bootloader, partition table e aplicação num único arquivo, por isso grava tudo a partir do endereço 0). |
| `"<caminho>.bin"` | Arquivo local a ser gravado. |

**Saída obtida (resumo):**

```
Changing baud rate to 460800...
Configuring flash size...
Flash will be erased from 0x00000000 to 0x001d7fff...
Compressed 1932288 bytes to 1170306...
Writing at 0x001d7c00 [==============================] 100.0% 1170306/1170306 bytes...
Wrote 1932288 bytes (1170306 compressed) at 0x00000000 in 26.8 seconds (576.4 kbit/s).
Verifying written data...
Hash of data verified.
```

O esptool **comprime** os dados antes de transmitir (a placa descomprime
na hora de gravar), o que é mais rápido do que mandar os 1,9 MB crus pela
serial. Ao final, ele lê de volta e confere o hash — garantindo que a
gravação não foi corrompida.

---

## 8. Confirmar o REPL com `mpremote` (primeiro erro do relatório)

**Objetivo:** confirmar que o MicroPython recém-gravado está de fato
rodando e respondendo comandos.

**Exemplo fictício de uso do mpremote:**

```powershell
python -m mpremote connect COM7 exec "print(1 + 1)"
```

**Primeira tentativa real (falhou):**

```powershell
python -m mpremote install mpremote
python -m mpremote connect COM5 exec "import sys; print(sys.implementation)"
```

**Erro obtido:**

```
mpremote.transport.TransportError: could not enter raw repl
b'ESP-ROM:esp32c6-20220919\r\n...
MicroPython v1.28.0 on 2026-04-06; ESP32C6 module with ESP32C6
Type "help()" for more information.\r\n>>> '
```

**Diagnóstico:** o traceback mostra que o MicroPython **já estava rodando
perfeitamente** (o log de boot aparece completo, terminando no prompt
`>>>`) — o problema foi só que o `mpremote` tentou entrar em "raw REPL"
(modo usado para enviar código programaticamente) bem no instante em que
a placa tinha acabado de resetar após a gravação, e a UART ainda não
estava pronta para esse handshake.

**Correção:** simplesmente repetir o comando, sem nenhuma mudança de
código, já que a placa estava estável:

```powershell
python -m mpremote connect COM5 exec "import sys; print(sys.implementation); print(sys.platform)"
```

**Saída obtida (sucesso):**

```
(name='micropython', version=(1, 28, 0, ''), _machine='ESP32C6 module with ESP32C6', _mpy=12038, _build='ESP32_GENERIC_C6', _thread='GIL')
esp32
```

---

## 9. Scan de redes Wi-Fi (`wifi_scan.py`)

**Objetivo:** listar as redes Wi-Fi visíveis pelo rádio do ESP32-C6.

**Exemplo fictício** (scan mínimo, sem tratamento):

```python
import network
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
print(wlan.scan())
```

Isso já funciona, mas devolve uma lista de tuplas cruas — difícil de ler.
O script real formata isso como tabela.

**Código real (`wifi_scan.py`):**

```python
import network

wlan = network.WLAN(network.STA_IF)
wlan.active(True)

print("Escaneando redes Wi-Fi...")
networks = wlan.scan()

security_map = {0: "aberta", 1: "WEP", 2: "WPA-PSK", 3: "WPA2-PSK", 4: "WPA/WPA2-PSK", 5: "WPA2-ENT", 6: "WPA3-PSK"}

networks.sort(key=lambda n: n[3], reverse=True)

print(f"\nEncontradas {len(networks)} redes:\n")
print(f"{'SSID':<32} {'RSSI':>5} {'CH':>3}  SEGURANCA")
print("-" * 60)
for ssid, bssid, channel, rssi, authmode, hidden in networks:
    name = ssid.decode('utf-8', 'ignore') or "(oculta)"
    sec = security_map.get(authmode, f"?({authmode})")
    print(f"{name:<32} {rssi:>5} {channel:>3}  {sec}")
```

| Trecho | Explicação |
|---|---|
| `network.WLAN(network.STA_IF)` | Cria o objeto de controle da interface Wi-Fi em modo **estação** (cliente), que é o modo capaz de escanear redes ao redor (o modo Access Point não escaneia). |
| `wlan.active(True)` | Liga o rádio Wi-Fi. Sem isso, `scan()` falharia. |
| `wlan.scan()` | Retorna uma lista de tuplas `(ssid, bssid, channel, RSSI, authmode, hidden)` — uma por rede encontrada. |
| `security_map` | Dicionário que traduz o código numérico `authmode` (0 a 6) retornado pelo hardware para um rótulo legível. |
| `networks.sort(key=lambda n: n[3], reverse=True)` | Ordena a lista pelo 4º elemento de cada tupla (índice 3 = RSSI, força do sinal), do maior para o menor (`reverse=True`), ou seja, sinal mais forte primeiro. |
| `f"{name:<32} {rssi:>5} {channel:>3} ..."` | Formatação de string com alinhamento: `<32` alinha a String à esquerda em 32 colunas, `>5`/`>3` alinham números à direita — produz colunas alinhadas como uma tabela de texto. |
| `ssid.decode('utf-8', 'ignore')` | `ssid` vem como `bytes`; `decode` converte para `str`, e `'ignore'` descarta bytes que não sejam UTF-8 válido em vez de lançar erro. |

**Comando para rodar sem gravar permanentemente:**

```powershell
python -m mpremote connect COM5 run "C:\...\scratchpad\wifi_scan.py"
```

`run` envia o arquivo para a placa, executa uma vez, e **não** o salva no
sistema de arquivos da flash — diferente de `fs cp` (usado mais adiante),
que copia permanentemente.

**Saída obtida (resumo):** 11 redes encontradas, ordenadas por sinal, com
`CASA_2.4G` em primeiro lugar (RSSI -42 dBm, canal 6, WPA2-PSK).

---

## 10. Contexto de autorização antes de qualquer auditoria

Antes de rodar qualquer script que analisasse a segurança de uma rede
específica, foi necessário confirmar **de quem** era a rede e **que tipo**
de teste seria feito — testes de penetração (deauth, captura de handshake,
quebra de senha) em rede de terceiros sem autorização são ilegais no
Brasil (Lei 12.737/2012). O usuário confirmou que a rede-alvo
(`CASA_2.4G`) era a própria rede dele, e que o teste desejado era apenas
uma **avaliação passiva de configuração** (ler o modo de segurança
já exposto pelo scan, sem transmitir nenhum pacote de ataque) — por isso
o script da seção seguinte não tenta capturar handshake, nem enviar
deauth, nem forçar senha.

---

## 11. Auditoria passiva de uma rede específica (`wifi_audit.py`)

**Objetivo:** olhar mais de perto uma única rede (BSSID, canal, RSSI,
modo de segurança) e sinalizar riscos óbvios, sem qualquer transmissão
ofensiva.

**Exemplo fictício** (filtrando por SSID, sem análise):

```python
import network
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
for n in wlan.scan():
    if n[0] == b"MinhaRede":
        print(n)
```

**Código real (`wifi_audit.py`):**

```python
import network
import binascii

TARGET_SSID = "CASA_2.4G"

wlan = network.WLAN(network.STA_IF)
wlan.active(True)

print(f"Auditando rede: {TARGET_SSID}\n")
networks = wlan.scan()

security_map = {0: "aberta (SEM CRIPTOGRAFIA)", 1: "WEP", 2: "WPA-PSK", 3: "WPA2-PSK", 4: "WPA/WPA2-PSK", 5: "WPA2-ENTERPRISE", 6: "WPA3-PSK"}

matches = [n for n in networks if n[0].decode('utf-8', 'ignore') == TARGET_SSID]

if not matches:
    print(f"Rede '{TARGET_SSID}' nao encontrada no scan atual.")
else:
    print(f"Encontrado(s) {len(matches)} ponto(s) de acesso com esse SSID:\n")
    findings = []

    for ssid, bssid, channel, rssi, authmode, hidden in matches:
        bssid_str = binascii.hexlify(bssid, ':').decode()
        sec = security_map.get(authmode, f"desconhecido ({authmode})")
        print(f"  BSSID: {bssid_str}  Canal: {channel}  RSSI: {rssi} dBm  Seguranca: {sec}")

        if authmode in (0, 1):
            findings.append("CRITICO: autenticacao aberta ou WEP -- trafego pode ser interceptado/decifrado facilmente.")
        elif authmode in (2, 4):
            findings.append("ATENCAO: WPA (v1) presente -- protocolo antigo com falhas conhecidas (TKIP). Prefira desativar e usar so WPA2/WPA3.")
        elif authmode == 3:
            findings.append("OK: WPA2-PSK. Adequado se a senha for forte (16+ caracteres, sem palavras de dicionario).")
        elif authmode == 6:
            findings.append("BOM: WPA3-PSK. Protecao contra ataques offline de dicionario (SAE).")

    if len(matches) > 1:
        bssids = set(binascii.hexlify(n[1], ':').decode() for n in matches)
        if len(bssids) > 1:
            findings.append("INFO: multiplos BSSIDs para o mesmo SSID -- normal se for mesh/repetidor seu; se nao configurou isso, investigue (possivel AP falso/evil twin).")

    print("\nAchados:")
    for f in dict.fromkeys(findings):
        print(f"  - {f}")
```

| Trecho | Explicação |
|---|---|
| `binascii.hexlify(bssid, ':')` | `bssid` vem como 6 bytes crus (endereço MAC); `hexlify` converte para representação hexadecimal legível, usando `:` como separador entre cada byte (ex.: `80:86:44:8b:ca:ff`). |
| `[n for n in networks if n[0].decode(...) == TARGET_SSID]` | *List comprehension*: filtra, de todas as redes escaneadas, só as que têm o SSID exato desejado (pode haver mais de um ponto de acesso com o mesmo nome — mesh, repetidores, ou uma rede falsa "evil twin"). |
| Bloco `if authmode in (0, 1): ...` | Mapeia o código de segurança para um veredito de risco: aberta/WEP = crítico, WPA v1 = atenção (protocolo com falhas conhecidas), WPA2 = ok condicionado à senha, WPA3 = bom. |
| `set(binascii.hexlify(n[1], ':')...)` seguido de `len(bssids) > 1` | Se o mesmo SSID aparece com **BSSIDs (MACs) diferentes**, pode ser um mesh legítimo — ou um ataque de "evil twin" (AP falso imitando o nome da rede real). O script apenas **avisa**, não afirma. |
| `dict.fromkeys(findings)` | Truque comum em Python para remover duplicatas de uma lista **preservando a ordem** (um `set()` normal não garante ordem). |

**Limitação documentada no próprio relatório:** essa API de alto nível do
MicroPython não expõe detecção de **WPS** nem outros campos de frames
802.11 além dos já citados — isso exigiria acesso a frames brutos (modo
promíscuo), não disponível na API `network` padrão.

**Saída obtida:**

```
BSSID: 80:86:44:8b:ca:ff  Canal: 6  RSSI: -42 dBm  Seguranca: WPA2-PSK
Achados:
  - OK: WPA2-PSK. Adequado se a senha for forte (16+ caracteres, sem palavras de dicionario).
```

---

## 12. Servidor web — versão Access Point

### 12.1 Exemplo fictício de servidor socket mínimo

Antes do servidor real, um "hello world" de socket em MicroPython:

```python
import socket
s = socket.socket()
s.bind(socket.getaddrinfo("0.0.0.0", 80)[0][-1])
s.listen(1)
cl, addr = s.accept()
cl.send("HTTP/1.1 200 OK\r\n\r\nOla mundo")
cl.close()
```

Esse exemplo só atende **uma** requisição e depois trava (sem loop) — o
servidor real usa `while True` para atender indefinidamente.

### 12.2 Código real (`webserver.py`, versão Access Point)

```python
import network
import socket
import time
import machine
import gc

AP_SSID = "ESP32-C6-Server"
AP_PASSWORD = "microhttp1"

ap = network.WLAN(network.AP_IF)
ap.active(True)

while not ap.active():
    time.sleep(0.1)

ap.config(ssid=AP_SSID, password=AP_PASSWORD, authmode=3)

ip = ap.ifconfig()[0]
print(f"Access Point ativo: SSID={AP_SSID}  SENHA={AP_PASSWORD}")
print(f"Conecte-se a essa rede e acesse: http://{ip}/")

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
```

| Trecho | Explicação |
|---|---|
| `network.WLAN(network.AP_IF)` | Interface de rádio em modo **Access Point** — o ESP32 passa a criar sua própria rede Wi-Fi, em vez de se conectar a uma existente. |
| `authmode=3` | Código para WPA2-PSK (o mesmo mapeamento visto na seção 9/11). |
| `socket.getaddrinfo("0.0.0.0", 80)[0][-1]` | Resolve o endereço `0.0.0.0` (escutar em todas as interfaces) porta `80` (HTTP padrão) para a tupla de baixo nível que o socket precisa; `[0][-1]` pega o primeiro resultado e sua última posição (o endereço formatado). |
| `s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)` | Permite reabrir a mesma porta rapidamente após reiniciar o script, sem esperar o sistema liberar a porta anterior (evita erro `EADDRINUSE` em reinícios seguidos). |
| `s.listen(2)` | Começa a escutar conexões, com fila de até 2 conexões pendentes aguardando `accept()`. |
| `s.accept()` | Bloqueia até um cliente conectar; retorna um novo socket (`cl`) exclusivo para essa conexão. |
| `cl.recv(1024)` | Lê até 1024 bytes da requisição HTTP recebida (suficiente para pegar a linha `GET /caminho HTTP/1.1`). |
| `request_str.split(' ')[1]` | A primeira linha de uma requisição HTTP é `MÉTODO /caminho HTTP/1.1`; dividindo por espaço, o índice `[1]` é o caminho pedido (`/`, `/led/on`, etc.). |
| `neopixel.NeoPixel(machine.Pin(8), 1)` | Controla o LED RGB endereçável (WS2812) ligado ao GPIO8 da placa ESP32-C6-DevKitC — `1` é o número de LEDs na tira/único LED. |
| `try/except` ao importar `neopixel` | Se a placa não tiver esse LED (ou o pino for outro), o servidor continua funcionando sem a funcionalidade de LED, em vez de travar. |

### 12.3 Erro real encontrado: `OSError: Wifi Invalid Mode`

**Primeira versão (com bug), na ordem errada:**

```python
ap = network.WLAN(network.AP_IF)
ap.config(ssid=AP_SSID, password=AP_PASSWORD, authmode=3)   # <-- config() ANTES de active(True)
ap.active(True)
```

**Erro obtido ao rodar:**

```
Traceback (most recent call last):
  File "<stdin>", line 11, in <module>
OSError: Wifi Invalid Mode
```

**Diagnóstico:** no MicroPython para ESP32, `config()` só pode ser chamado
**depois** que a interface está ativa (`active(True)`) — chamar antes
deixa o driver Wi-Fi em um estado inconsistente, e o erro genérico
`Wifi Invalid Mode` é o sintoma disso.

**Correção (ordem trocada, é o código já mostrado na seção 12.2):**

```python
ap = network.WLAN(network.AP_IF)
ap.active(True)

while not ap.active():
    time.sleep(0.1)

ap.config(ssid=AP_SSID, password=AP_PASSWORD, authmode=3)
```

O laço `while not ap.active(): time.sleep(0.1)` espera ativamente até a
interface reportar que está de fato ligada antes de prosseguir, porque
`active(True)` pode retornar antes do driver terminar de subir.

### 12.4 Testar, depois gravar como `main.py`

**Testar em segundo plano (sem persistir):**

```powershell
python -m mpremote connect COM5 run "C:\...\scratchpad\webserver.py"
```

Rodado com `run_in_background: true` porque esse script tem um
`while True` — nunca retorna sozinho.

**Depois de validar, gravar permanentemente:**

```powershell
python -m mpremote connect COM5 fs cp "C:\...\scratchpad\webserver.py" :main.py
python -m mpremote connect COM5 fs ls
```

| Parte | O que faz |
|---|---|
| `fs cp <origem> :main.py` | Copia o arquivo local para o sistema de arquivos da placa, salvando como `main.py`. O prefixo `:` indica "caminho dentro da placa" (convenção do mpremote para distinguir do sistema de arquivos local). `main.py` é o nome especial que o MicroPython executa automaticamente logo após `boot.py`, toda vez que a placa liga/reseta. |
| `fs ls` | Lista os arquivos presentes na raiz do sistema de arquivos da placa. |

**Saída obtida:**

```
ls :
         139 boot.py
        2257 main.py
```

**Confirmar que sobe sozinho após reset:**

```powershell
python -m mpremote connect COM5 reset
```

`reset` pulsa o pino de reset da placa (via RTS) e reinicia a execução do
zero — usado aqui para provar que `main.py` roda sem depender de nenhum
comando manual subsequente.

---

## 13. Diagnóstico do `ERR_CONNECTION_TIMED_OUT`

Ao tentar abrir `http://192.168.4.1/` no navegador, o usuário recebeu
`ERR_CONNECTION_TIMED_OUT`. Diagnóstico em camadas, da mais simples à
mais específica:

**Passo 1 — tentar listar redes Wi-Fi visíveis pelo Windows (com pipe), que falhou:**

```powershell
netsh wlan show networks mode=Bssid | Select-String -Pattern "SSID|Signal|Authentication" -Context 0,0
```

```
<error>Exit code 1</error>
```

| Parte | O que faz |
|---|---|
| `netsh wlan show networks mode=Bssid` | Comando nativo do Windows para listar redes Wi-Fi visíveis, incluindo o BSSID (MAC) de cada ponto de acesso. |
| `\| Select-String -Pattern "SSID\|Signal\|Authentication" -Context 0,0` | Filtra a saída de texto, mantendo só linhas que casem com a regex (SSID, força de sinal, ou modo de autenticação), com `-Context 0,0` (nenhuma linha extra antes/depois da correspondência). |

O comando falhou (código de saída 1) **antes mesmo de o `Select-String`
rodar de fato** — sinal de que o problema estava no `netsh`, não no filtro.

**Passo 2 — isolar a causa, removendo o pipe:**

```powershell
netsh wlan show networks mode=Bssid
```

```
O Serviço de Configuração Automática sem Fio (wlansvc) não está em execução.
```

**Diagnóstico:** o serviço do Windows responsável por Wi-Fi está parado —
sintoma comum quando a máquina não possui adaptador Wi-Fi.

**Passo 3 — confirmar hardware de rede da máquina:**

```powershell
Get-NetAdapter | Select-Object Name, InterfaceDescription, Status, MediaType
```

```
Name            InterfaceDescription                     Status MediaType
----            --------------------                     ------ ---------
vEthernet (WSL) Hyper-V Virtual Ethernet Adapter          Up     802.3
Tailscale       Tailscale Tunnel                          Up     IP
Ethernet 2      Realtek Gaming 2.5GbE Family Controller   Up     802.3
```

**Confirmado:** o PC usado para rodar os comandos **não tem adaptador
Wi-Fi** — só Ethernet, uma interface virtual do WSL e um túnel Tailscale.
Ou seja, quem precisava se conectar à rede `ESP32-C6-Server` era outro
dispositivo (celular), não esse PC.

**Passo 4 — confirmar, do lado do ESP32, se algum cliente chegou a se
associar ao Access Point** (verificação de camada 2, direto no rádio da
placa):

```powershell
python -m mpremote connect COM5 exec "import network; ap=network.WLAN(network.AP_IF); print('active:', ap.active()); print('ifconfig:', ap.ifconfig()); print('stations:', ap.status('stations'))"
```

| Parte | O que faz |
|---|---|
| `ap.status('stations')` | Retorna a lista de dispositivos (MACs) atualmente associados a este Access Point. Uma lista vazia significa que nenhum cliente chegou a se conectar na camada de rádio — o problema é anterior a qualquer coisa em HTTP. |

**Saída obtida:**

```
active: True
ifconfig: ('192.168.4.1', '255.255.255.0', '192.168.4.1', '0.0.0.0')
stations: []
```

**Causa raiz confirmada:** o AP estava ativo e correto — só que **nenhum
dispositivo tinha se conectado a ele ainda**. O usuário confirmou em
seguida que o celular estava, na verdade, conectado à rede de internet de
casa, não à rede do ESP32.

> **Nota:** rodar `mpremote exec` interrompe momentaneamente o laço
> `while True` do servidor (o mpremote manda um Ctrl-C para entrar em modo
> "raw REPL" antes de executar o comando). Por isso, depois de cada
> diagnóstico assim, foi necessário `mpremote connect COM5 reset` de novo
> para o servidor voltar a rodar normalmente.

---

## 14. Migração para modo Estação (conectar na Wi-Fi de casa)

**Motivação:** em vez do celular precisar trocar de rede (e ficar sem
internet) toda vez para acessar o servidor, o ESP32 passa a **entrar na
rede de casa** como mais um dispositivo cliente — assim fica acessível
pelo IP local, sem sacrificar a conexão à internet de quem acessa.

**Exemplo fictício de conexão STA:**

```python
import network
wlan = network.WLAN(network.STA_IF)
wlan.active(True)
wlan.connect("MinhaRede", "minhasenha")
```

Isso já conecta, mas sem checar se deu certo nem ter um limite de tempo —
se a senha estiver errada, o código trava esperando para sempre.

**Código real (`webserver.py`, versão final — STA):**

```python
import network
import socket
import time
import machine
import gc

WIFI_SSID = "CASA_2.4G"
WIFI_PASSWORD = "SENHA_WIFI_CASA"  # placeholder -- valor real mascarado neste relatório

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

# (o restante do arquivo -- deteccao do LED neopixel, funcao page(),
#  e o loop do servidor socket -- e identico ao da secao 12.2)
```

> **Nota sobre a senha:** o valor real usado nos comandos desta sessão foi
> a senha de Wi-Fi doméstica informada pelo usuário. Ela foi **mascarada**
> neste relatório (`SENHA_WIFI_CASA`) porque este arquivo pode ser
> compartilhado ou armazenado fora do ambiente original; o arquivo
> `main.py` gravado de fato na placa contém a senha real, já que ela
> precisa estar lá para o ESP32 conseguir se conectar sozinho após reiniciar.

| Trecho novo em relação à versão AP | Explicação |
|---|---|
| `ap.active(False)` | Desliga explicitamente a interface Access Point, para a placa parar de anunciar a rede `ESP32-C6-Server` (evita ter duas redes simultâneas sem necessidade). |
| `sta.connect(WIFI_SSID, WIFI_PASSWORD)` | Inicia a tentativa de associação à rede indicada — operação assíncrona (retorna na hora, a conexão real acontece em segundo plano). |
| `while not sta.isconnected() and (time.time() - start) < timeout` | Espera ativamente até **ou** a conexão ter sucesso **ou** o timeout de 20 segundos estourar — evita travar para sempre em caso de senha errada ou rede fora de alcance. |
| `raise SystemExit` | Se o timeout estourar sem conectar, encerra o script deliberadamente em vez de tentar iniciar um servidor HTTP sem rede. |

**Teste em segundo plano antes de gravar:**

```powershell
python -m mpremote connect COM5 run "C:\...\scratchpad\webserver.py"
```

**Saída obtida:**

```
Conectando em CASA_2.4G...
Conectado! IP: 192.168.1.12
Acesse: http://192.168.1.12/
Servidor HTTP escutando na porta 80
```

**Gravação definitiva:**

```powershell
python -m mpremote connect COM5 fs cp "C:\...\scratchpad\webserver.py" :main.py
python -m mpremote connect COM5 reset
```

Mesmo padrão da seção 12.4: primeiro testar com `run` (não persiste),
validar a saída, só então `fs cp` para `:main.py` (persiste) e `reset`
para confirmar o boot automático.

---

## 15. Resumo final

### 15.1 Fluxo de dados

```
PC (Windows)
   │  USB (serial virtual via chip CH343)
   ▼
COM5
   │  protocolo serial do bootloader/REPL MicroPython
   ▼
ESP32-C6
   │  rádio Wi-Fi, modo estação (STA)
   ▼
Roteador de casa (CASA_2.4G)
   │  DHCP atribui 192.168.1.12
   ▼
Servidor HTTP (socket, porta 80) rodando dentro do main.py
   │
   ▼
Celular/PC na mesma rede acessa http://192.168.1.12/
```

### 15.2 Referência rápida de comandos

| Ferramenta | Comando base | Uso nesta sessão |
|---|---|---|
| PowerShell | `Get-CimInstance`, `Get-NetAdapter`, `netsh wlan` | Descobrir porta COM e diagnosticar rede do PC |
| pip | `python -m pip install <pacote>` | Instalar `pyserial`, `esptool`, `mpremote` |
| esptool | `python -m esptool --port COM5 chip_id \| erase-flash \| write-flash` | Identificar chip, apagar e gravar firmware |
| curl | `curl -L -o <arquivo> <url>` | Baixar o `.bin` do MicroPython |
| mpremote | `run`, `exec`, `fs cp`, `fs ls`, `reset` | Testar scripts, gravar `main.py`, inspecionar e reiniciar a placa |

### 15.3 Arquivos gravados na placa (`:main.py` ao longo do tempo)

1. `wifi_scan.py` — rodado via `run` (não persistido).
2. `wifi_audit.py` — rodado via `run` (não persistido).
3. `webserver.py` (versão Access Point) — persistido como `main.py`,
   depois substituído.
4. `webserver.py` (versão Estação/STA, conectando em `CASA_2.4G`) —
   versão final, persistida como `main.py`.
