from http.client import HTTPSConnection
import os
import ssl
import unittest
from unittest.mock import patch
from xmlrpc.client import dumps, loads

from rtorrent_pro_mcp import rpc
from rtorrent_pro_mcp.monitor import demo_source


def example():
    return dumps((demo_source()(),), methodresponse=True).encode()


class TransportTests(unittest.TestCase):
    def test_projection(self):
        args, method = loads(rpc.BODY)
        self.assertEqual(method, "d.multicall2")
        self.assertEqual(args, ("", "main", "d.hash=", "d.complete=", "d.is_active=", "d.state=",
                                "d.size_bytes=", "d.left_bytes=", "d.up.rate=", "d.down.rate=",
                                "d.is_hash_checking=", "d.hashing_failed="))

    def test_xml(self):
        self.assertEqual(rpc.parse(example()), demo_source()())

    def test_i8(self):
        payload = example().replace(b"<int>4096</int>", b"<i8>5000000000</i8>")
        self.assertEqual(rpc.parse(payload)[0][4], 5000000000)

    def test_reject(self):
        for payload in [rpc.BODY, b"<!DOCTYPE test>" + example(), b"\x00" + example(),
                        b"x" * (rpc.MAX_RESPONSE + 1), dumps(("hello",), methodresponse=True).encode()]:
            with self.assertRaises(ValueError):
                rpc.parse(payload)

    def test_hosts(self):
        for host in ["", "http://host", "host:80", "host@remote", "x/y", "x#fragment", "a..b", "x\n"]:
            with self.assertRaises(ValueError):
                rpc.validate_host(host)

    def test_auth_required(self):
        with patch.dict(os.environ, {"RTMON_USER": "", "RTMON_PASSWORD": ""}), self.assertRaises(ValueError):
            rpc.Reader("example.invalid")

    def test_https_contract(self):
        with patch.dict(os.environ, {"RTMON_USER": "demo", "RTMON_PASSWORD": "fake"}), \
                patch.object(rpc, "HTTPSConnection", spec=HTTPSConnection) as constructor:
            reader = rpc.Reader("example.invalid")
            client = constructor.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.getheader.side_effect = lambda name, default: "text/xml; charset=utf-8" if name == "Content-Type" else default
            response.read1.side_effect = [example(), b""]
            self.assertEqual(reader(), demo_source()())
            tls = constructor.call_args.kwargs["context"]
            self.assertTrue(tls.check_hostname)
            self.assertEqual(tls.verify_mode, ssl.CERT_REQUIRED)
            self.assertEqual(client.request.call_args.args[:3], ("POST", "/RPC2", rpc.BODY))
            client.close.assert_called_once()

    def test_no_redirect_or_retry(self):
        with patch.dict(os.environ, {"RTMON_USER": "demo", "RTMON_PASSWORD": "fake"}), \
                patch.object(rpc, "HTTPSConnection") as constructor:
            client = constructor.return_value
            response = client.getresponse.return_value
            response.status = 302
            response.getheader.return_value = "text/xml"
            with self.assertRaises(ValueError):
                rpc.Reader("example.invalid")()
            client.request.assert_called_once()
            client.close.assert_called_once()
