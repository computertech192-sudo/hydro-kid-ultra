import network, time, gc, ujson, urequests
from hx711 import HX711

WIFI_SSID = "realme 12x 5G"
WIFI_PASS = "umadevi123"
API_URL = "https://YOUR-REAL-DOMAIN.vercel.app/api/weight"
DEVICE_KEY = "YOUR_DEVICE_KEY"
SCALE = 420.0   # from calibrate.py

hx = HX711(16, 4)
wlan = network.WLAN(network.STA_IF)


def connect():
    wlan.active(True)
    if not wlan.isconnected():
        wlan.connect(WIFI_SSID, WIFI_PASS)
        for _ in range(30):
            if wlan.isconnected():
                break
            time.sleep(1)
    return wlan.isconnected()


def send(g):
    if not connect():
        return False
    try:
        r = urequests.post(
            API_URL,
            data=ujson.dumps({"weight_g": round(g, 1)}),
            headers={"Content-Type": "application/json", "X-Device-Key": DEVICE_KEY},
        )
        ok = r.status_code == 200
        r.close()
        gc.collect()
        print("sent", round(g, 1), "->", ok)
        return ok
    except Exception as e:
        print("send error:", e)
        return False


connect()
print("Taring: keep the coaster EMPTY...")
time.sleep(3)
offset = hx.read_avg(20)
print("Ready. Place the bottle.")

last_val, last_sent, stable = None, None, 0

while True:
    g = (hx.read_avg(5) - offset) / SCALE
    stable = stable + 1 if (last_val is not None and abs(g - last_val) < 3) else 0
    last_val = g

    # only report when the weight is steady and a bottle is on the coaster
    if stable >= 3 and g > 15:
        if last_sent is None or abs(g - last_sent) >= 2:
            if send(g):
                last_sent = g
    time.sleep(0.5)
