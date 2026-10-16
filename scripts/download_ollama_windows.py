"""Download the pinned official installer, verifying GitHub's release SHA-256."""
from pathlib import Path
import hashlib
import json
import http.client
import socket
import ssl
import time
from urllib.request import HTTPSHandler, build_opener

VERSION = "0.40.4"
EXPECTED = "45fcd47d70dd047ab95736802e71a7497ef1a473a50470471fc2fb0eb90badde"
ROOT = Path(__file__).resolve().parents[1]


class RetryingHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        # A CDN address may fail TLS while another address in its official DNS
        # answer works. Retry those addresses; preserve SNI and certificate checks.
        addresses = list(dict.fromkeys(item[4][0] for item in socket.getaddrinfo(
            self.host, self.port, type=socket.SOCK_STREAM)))
        error = None
        for address in addresses:
            self._create_connection = lambda target, timeout, source_address=None, ip=address: socket.create_connection(
                (ip, self.port), timeout, source_address)
            try:
                super().connect()
                return
            except (ssl.SSLError, OSError) as failure:
                error = failure
                if self.sock:
                    self.sock.close()
                    self.sock = None
        raise error


class RetryingHTTPSHandler(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(RetryingHTTPSConnection, req, context=self._context)


def urlopen(url, timeout):
    return build_opener(RetryingHTTPSHandler()).open(url, timeout=timeout)


def main():
    folder = ROOT/".tools/ollama-installer"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder/f"OllamaSetup-{VERSION}.exe"
    if target.is_file():
        with target.open("rb") as existing:
            if hashlib.file_digest(existing, "sha256").hexdigest() == EXPECTED:
                print("Verified installer already present: " + str(target), flush=True)
                return
    with urlopen(f"https://api.github.com/repos/ollama/ollama/releases/tags/v{VERSION}", timeout=30) as response:
        release = json.load(response)
    asset = next(a for a in release["assets"] if a["name"] == "OllamaSetup.exe")
    if asset.get("digest") != "sha256:"+EXPECTED:
        raise RuntimeError("Official release checksum differs from the pinned installer")
    downloaded, stamp = 0, time.monotonic()
    digest = hashlib.sha256()
    partial = target.with_suffix(".part")
    with urlopen(asset["browser_download_url"], timeout=60) as source, partial.open("wb") as output:
        while chunk := source.read(2*1024*1024):
            output.write(chunk)
            digest.update(chunk)
            downloaded += len(chunk)
            if time.monotonic()-stamp > 15:
                print(f"Official Ollama installer: {downloaded/asset['size']:.0%} ({downloaded/1e6:.0f} MB)", flush=True)
                stamp = time.monotonic()
    if downloaded != asset["size"] or digest.hexdigest() != EXPECTED:
        raise RuntimeError("Installer download failed its size/SHA-256 check; it will not be executed")
    partial.replace(target)
    print("SHA-256 verified: " + str(target), flush=True)


if __name__ == "__main__":
    main()
