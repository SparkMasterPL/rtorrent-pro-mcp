"""One fixed read. No general-purpose RPC proxy."""
from base64 import b64encode
from http.client import HTTPSConnection
import os
import re
import ssl
import time
from xmlrpc.client import dumps, loads

FIELDS = ("d.hash", "d.complete", "d.is_active", "d.state", "d.size_bytes",
          "d.left_bytes", "d.up.rate", "d.down.rate", "d.is_hash_checking", "d.hashing_failed")
BODY = dumps(("", "main", *(f + "=" for f in FIELDS)), methodname="d.multicall2").encode("ascii")
MAX_RESPONSE = 8 * 1024 * 1024


def parse(data):
    if (len(data) > MAX_RESPONSE or b"\x00" in data or b"<!" in data
            or b"<methodResponse>" not in data or b"<methodCall>" in data):
        raise ValueError("Invalid RPC envelope.")
    # Only ASCII numbers, hashes and XML-RPC markup are needed.
    params, method = loads(data.decode("ascii"))
    if method is not None or len(params) != 1 or type(params[0]) is not list:
        raise ValueError("Unexpected RPC payload.")
    return params[0]


def validate_host(host):
    if not 1 <= len(host) <= 253 or not all(
        re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", part)
        for part in host.split(".")
    ):
        raise ValueError("Expected DNS name or IPv4 address.")


class Reader:
    def __init__(self, host, port=443, ca_file=None):
        validate_host(host)
        if not 1 <= port <= 65535:
            raise ValueError("Invalid port.")
        user = os.environ.get("RTMON_USER", "")
        password = os.environ.get("RTMON_PASSWORD", "")
        if not user or not password or ":" in user or any(c in user + password for c in "\r\n"):
            raise ValueError("Missing or invalid credentials.")
        self._auth = "Basic " + b64encode(f"{user}:{password}".encode()).decode("ascii")
        self._host, self._port = host, port
        self._tls = ssl.create_default_context(cafile=ca_file)
        self._tls.minimum_version = ssl.TLSVersion.TLSv1_2

    def __call__(self):
        conn = HTTPSConnection(self._host, self._port, timeout=10, context=self._tls)
        try:
            start = time.monotonic()
            conn.request("POST", "/RPC2", BODY, {"Content-Type": "text/xml",
                         "Accept-Encoding": "identity", "Authorization": self._auth,
                         "Connection": "close"})
            resp = conn.getresponse()
            mime = resp.getheader("Content-Type", "").split(";")[0].lower().strip()
            if resp.status != 200 or mime not in ("text/xml", "application/xml"):
                raise ValueError("Unexpected HTTP response.")
            if resp.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Unsupported encoding.")
            data = bytearray()
            while True:
                chunk = resp.read1(65536)
                if time.monotonic() - start > 20 or len(data) + len(chunk) > MAX_RESPONSE:
                    raise ValueError("Exceeded read budget.")
                if not chunk:
                    break
                data.extend(chunk)
            return parse(bytes(data))
        finally:
            conn.close()
