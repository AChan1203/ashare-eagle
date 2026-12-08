import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import server
port = server.serve(int(sys.argv[1]) if len(sys.argv) > 1 else 18765)
print("port", port, flush=True)
while True:
    time.sleep(5)
