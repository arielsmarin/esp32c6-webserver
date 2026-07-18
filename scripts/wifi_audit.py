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

print("\nRecomendacoes gerais (nao verificaveis remotamente por este scan):")
print("  - Desative WPS no roteador (reduz risco de bruteforce de PIN).")
print("  - Use WPA2/WPA3 com senha de 16+ caracteres aleatorios.")
print("  - Atualize o firmware do roteador.")
print("  - Desative WAN/gerenciamento remoto se nao usar.")
