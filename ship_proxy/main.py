from http.server import BaseHTTPRequestHandler, HTTPServer
import socket
import threading
import queue
import urllib.parse
import select
import sys

# Change OFFSHORE_HOST to the container name for the Docker network
OFFSHORE_HOST = "offshore_proxy_container"
OFFSHORE_PORT = 9999

def send_message(sock, payload):
    length = len(payload)
    header = length.to_bytes(4, "big")
    sock.sendall(header + payload)

def read_message(sock):
    try:
        header = sock.recv(4)
        if not header:
            return None
        length = int.from_bytes(header, "big")
        payload = b""
        while len(payload) < length:
            payload += sock.recv(length - len(payload))
        return payload
    except Exception as e:
        print(f"[ship] Error reading message: {e}")
        return None

def forward_raw_tunnel(sock1, sock2):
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
    finally:
        sock1.close()
        sock2.close()

class ProxyHandler(BaseHTTPRequestHandler):
    def do_CONNECT(self):
        offshore_sock = socket.create_connection((OFFSHORE_HOST, OFFSHORE_PORT))
        
        connect_req = self.raw_requestline + b"".join(
            f"{k}: {v}\r\n".encode() for k, v in self.headers.items()
        ) + b"\r\n"
        send_message(offshore_sock, connect_req)
        
        resp_from_offshore = read_message(offshore_sock)
        
        if resp_from_offshore and b"200 Connection Established" in resp_from_offshore:
            self.send_response(200, "Connection Established")
            self.end_headers()
            
            forward_raw_tunnel(self.connection, offshore_sock)
        else:
            self.send_response(502, "Bad Gateway")
            self.end_headers()
            offshore_sock.close()

    def handle_http_request(self):
        offshore_sock = socket.create_connection((OFFSHORE_HOST, OFFSHORE_PORT))
        
        raw_request = self.raw_requestline + b"".join(
            f"{k}: {v}\r\n".encode() for k, v in self.headers.items()
        ) + b"\r\n"
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            raw_request += self.rfile.read(content_length)

        send_message(offshore_sock, raw_request)
        response_bytes = read_message(offshore_sock)
        
        if response_bytes:
            self.wfile.write(response_bytes)
        
        offshore_sock.close()

    def do_GET(self):
        self.handle_http_request()
    
    def do_POST(self):
        self.handle_http_request()

    def do_PUT(self):
        self.handle_http_request()
        
    def do_DELETE(self):
        self.handle_http_request()

    def log_message(self, format, *args):
        return

def main():
    server = HTTPServer(("0.0.0.0", 8080), ProxyHandler)
    print("[ship] HTTP proxy listening on 0.0.0.0:8080")
    server.serve_forever()

if __name__ == "__main__":
    main()