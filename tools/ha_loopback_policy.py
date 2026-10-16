"""Additional harness policy: only ephemeral TCP listeners owned by this process."""

import socket
import weakref


class LoopbackPolicy:
    """Do not permit connections to arbitrary services already on loopback."""

    def __init__(self):
        self.listeners = weakref.WeakSet()

    def owns_port(self, port):
        for listener in tuple(self.listeners):
            try:
                if listener.getsockname() == ("127.0.0.1", port) and port != 0:
                    return True
            except OSError:
                continue
        return False

    def __call__(self, event, arguments):
        if event == "socket.sendmsg":
            # Python 3.14 asyncio.writelines uses TCP scatter/gather sendmsg.
            # Admit only connected streams attached to an owned listener; never
            # addressed messages, UDP or Unix ancillary-data service traffic.
            if len(arguments) == 2:
                stream, address = arguments
                if (
                    address is None
                    and stream.family == socket.AF_INET
                    and stream.type == socket.SOCK_STREAM
                ):
                    try:
                        local, peer = stream.getsockname(), stream.getpeername()
                        if local[0] == peer[0] == "127.0.0.1" and (
                            self.owns_port(local[1]) or self.owns_port(peer[1])
                        ):
                            return
                    except OSError:
                        pass
            raise PermissionError("Only owned connected TCP scatter/gather sends are allowed.")
        if event == "socket.__new__":
            _, family, kind, _ = arguments
            if family == getattr(socket, "AF_UNIX", None):
                return  # asyncio self-pipe only; Unix bind/connect still denied.
            if family == socket.AF_INET and kind == socket.SOCK_STREAM:
                return
            raise PermissionError("Only harness TCP sockets and asyncio self-pipes are allowed.")
        if event == "socket.bind":
            listener, address = arguments
            if listener.family == socket.AF_INET and address == ("127.0.0.1", 0):
                self.listeners.add(listener)
                return
            raise PermissionError("Only ephemeral numeric loopback listeners are allowed.")
        if event == "socket.connect":
            _, address = arguments
            if (
                isinstance(address, tuple)
                and len(address) == 2
                and address[0] == "127.0.0.1"
                and self.owns_port(address[1])
            ):
                return
            raise PermissionError("Only this harness's loopback listeners may be contacted.")
        if event == "socket.getaddrinfo":
            host, port, *_ = arguments
            if host == "127.0.0.1" and self.owns_port(port):
                return
            raise PermissionError("DNS and unowned destinations are forbidden.")
        if event in {
            "socket.gethostbyname",
            "socket.gethostbyaddr",
            "socket.sendto",
            "socket.getnameinfo",
        }:
            raise PermissionError("DNS, datagrams and external services are forbidden.")
