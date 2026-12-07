from hx711 import HX711
import time
hx = HX711(16, 4)
print("Remove everything from the coaster...")
time.sleep(5)
empty = hx.read_avg(20)
print("EMPTY =", empty)
print("Place a KNOWN weight (e.g. 500 g) now...")
time.sleep(8)
loaded = hx.read_avg(20)
print("LOADED =", loaded)
grams = 500  # <-- change to your known weight
print("SCALE =", (loaded - empty) / grams)
