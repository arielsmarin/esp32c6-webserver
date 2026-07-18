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
