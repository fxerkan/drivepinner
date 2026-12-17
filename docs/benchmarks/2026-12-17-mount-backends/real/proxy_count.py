# CONNECT proxy that counts bytes coming down from the provider (COUNT file) and stalls every connection while STALL exists
import socket, threading, sys, os, time
PORT, STALL, COUNT = int(sys.argv[1]), sys.argv[2], sys.argv[3]
down = [0]
def pipe(a, b, count):
    try:
        while (d := a.recv(65536)):
            while os.path.exists(STALL): time.sleep(0.2)
            if count: down[0] += len(d)
            b.sendall(d)
    except OSError: pass
    finally:
        for s in (a, b):
            try: s.close()
            except OSError: pass
def handle(c):
    host, port = c.recv(65536).decode("latin1").split()[1].split(":")
    u = socket.create_connection((host, int(port)))
    c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
    threading.Thread(target=pipe, args=(c, u, False), daemon=True).start(); pipe(u, c, True)
def dump():
    while True:
        open(COUNT + ".tmp", "w").write(str(down[0])); os.replace(COUNT + ".tmp", COUNT); time.sleep(0.3)
threading.Thread(target=dump, daemon=True).start()
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", PORT)); s.listen(64)
while True:
    c, _ = s.accept(); threading.Thread(target=handle, args=(c,), daemon=True).start()
