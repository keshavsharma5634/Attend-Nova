"""
Makes network connections use IPv4 first.

On some Windows networks the computer tries an IPv6 address that does not work, waits about 21 seconds
for it to fail, and only then falls back to IPv4. Every new database connection can pay that wait.
Importing this module once, before anything connects, removes it.
"""
import socket

_original_getaddrinfo = socket.getaddrinfo


def _ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
    results = _original_getaddrinfo(host, port, family, type, proto, flags)
    ipv4 = [item for item in results if item[0] == socket.AF_INET]
    return ipv4 or results


if socket.getaddrinfo is _original_getaddrinfo:
    socket.getaddrinfo = _ipv4_first
