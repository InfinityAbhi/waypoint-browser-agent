import ipaddress
import socket
from urllib.parse import urlsplit


class PolicyViolation(ValueError):
    pass


def origin(url: str) -> str:
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError as error:
        raise PolicyViolation("Malformed URL") from error
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise PolicyViolation("Only credential-free HTTP(S) URLs are permitted")
    host = parsed.hostname.lower().rstrip(".")
    if ":" in host:
        host = f"[{host}]"
    default = 443 if parsed.scheme == "https" else 80
    return f"{parsed.scheme}://{host}" + (f":{port}" if port and port != default else "")


class NetworkPolicy:
    def __init__(self, allowed_origins: list[str], *, allow_loopback: bool = False):
        self.origins = {origin(url) for url in allowed_origins}
        self.allow_loopback = allow_loopback

    def check(self, url: str, method: str = "GET", *, resolve: bool = True) -> None:
        if method not in {"GET", "HEAD"}:
            raise PolicyViolation("Only read navigation is permitted")
        if origin(url) not in self.origins:
            raise PolicyViolation("Origin is outside the task allowlist")
        host = urlsplit(url).hostname
        try:
            addresses = [ipaddress.ip_address(host)]
        except ValueError:
            if not resolve:
                return
            addresses = [
                ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, None)
            ]
        for address in addresses:
            if address.is_loopback and self.allow_loopback:
                continue
            if not address.is_global:
                raise PolicyViolation(
                    "Private, link-local and reserved network addresses are blocked"
                )
