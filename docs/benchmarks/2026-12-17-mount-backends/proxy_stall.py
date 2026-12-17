# CONNECT proxy; while the file STALL exists every connection stops moving data (the provider "stops answering")
import socket, threading, sys, os, time
STALL = sys.argv[2]
def pipe(a, b):
    try:
        while (d := a.recv(65536)):
            while os.path.exists(STALL): time.sleep(0.2)
            b.sendall(d)
    except OSError: pass
    finally:
        for s in (a, b):
            try: s.close()
            except OSError: pass
def handle(c):
    req = c.recv(65536).decode("latin1")
    host, port = req.split()[1].split(":")
    u = socket.create_connection((host, int(port)))
    c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
    threading.Thread(target=pipe, args=(c, u), daemon=True).start(); pipe(u, c)
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("127.0.0.1", int(sys.argv[1]))); s.listen(64)
while True:
    c, _ = s.accept(); threading.Thread(target=handle, args=(c,), daemon=True).start()
