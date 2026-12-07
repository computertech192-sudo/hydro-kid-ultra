import requests

API_URL = "https://YOUR-REAL-DOMAIN.vercel.app/api/weight"
DEVICE_KEY = "YOUR_DEVICE_KEY"

weight = 0.0

def send(g):
    global weight
    weight = max(0.0, g)
    try:
        r = requests.post(API_URL, json={"weight_g": round(weight, 1)},
                          headers={"X-Device-Key": DEVICE_KEY}, timeout=15)
        print("  weight", round(weight, 1), "g -> server", r.status_code)
    except Exception as e:
        print("  error:", e)

print("HydroKid coaster simulator")
print("  p = place full bottle (500 g)")
print("  s = take a sip (-120 g)")
print("  r = refill bottle (+500 g)")
print("  x = remove bottle")
print("  q = quit")

while True:
    c = input("> ").strip().lower()
    if c == "p":
        send(500)
    elif c == "s":
        send(weight - 120)
    elif c == "r":
        send(weight + 500)
    elif c == "x":
        send(0)
    elif c == "q":
        break
