import socket
import threading
import http.client
import urllib.parse
import select

def forward_http_request(request_bytes):
    """Forward HTTP request and return raw response bytes."""
    try:
        request_line, rest = request_bytes.split(b"\r\n", 1)
        method, url, _ = request_line.decode().split()
        parsed = urllib.parse.urlparse(url)

        conn = http.client.HTTPConnection(parsed.hostname, parsed.port or 80, timeout=10)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        conn.request(method, path, body=rest) # Pass the body correctly
        resp = conn.getresponse()

        response_bytes = f"HTTP/1.1 {resp.status} {resp.reason}\r\n".encode()
        for h, v in resp.getheaders():
            response_bytes += f"{h}: {v}\r\n".encode()
        response_bytes += b"\r\n" + resp.read()
        return response_bytes
    except Exception as e:
        print(f"Error forwarding request: {e}")
        return f"HTTP/1.1 502 Bad Gateway\r\n\r\nError: {e}".encode()

def forward_raw_tunnel(sock1, sock2):
    """Bidirectional raw TCP tunnel."""
    sockets = [sock1, sock2]
    try:
        while True:
            r, _, _ = select.select(sockets, [], [])
            for s in r:
                data = s.recv(4096)
                if not data:
                    return
                if s is sock1:
                    sock2.sendall(data)
                else:
                    sock1.sendall(data)
    except Exception:
        pass

def handle_ship_connection(ship_sock, addr):
    print(f"[offshore] ship connected {addr}")
    try:
        while True:
            # Read only the 4-byte length header
            header = ship_sock.recv(4)
            if not header:
                break
            length = int.from_bytes(header, "big")
            
            payload = b""
            while len(payload) < length:
                payload += ship_sock.recv(length - len(payload))

            if payload.startswith(b"CONNECT"):
                connect_line = payload.split(b"\r\n", 1)[0].decode()
                _, target, _ = connect_line.split()
                host, port = target.split(":")
                port = int(port)
                print(f"[offshore] CONNECT to {host}:{port}")
                
                remote_sock = socket.create_connection((host, port))
                response = b"HTTP/1.1 200 Connection Established\r\n\r\n"
                ship_sock.sendall(len(response).to_bytes(4, "big") + response) # Send length header
                forward_raw_tunnel(ship_sock, remote_sock)
                break
            else:
                resp = forward_http_request(payload)
                ship_sock.sendall(len(resp).to_bytes(4, "big") + resp) # Send length header
    except Exception as e:
        print(f"[offshore] error: {e}")
    finally:
        ship_sock.close()
        print(f"[offshore] ship disconnected")

def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("0.0.0.0", 9999))
    server.listen(5)
    print("[offshore] listening on 0.0.0.0:9999")

    while True:
        sock, addr = server.accept()
        threading.Thread(target=handle_ship_connection, args=(sock, addr), daemon=True).start()

if __name__ == "__main__":
    main()