"""Bound requests to the explicitly configured local or provider endpoint."""
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from fastapi import HTTPException


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


direct_http = build_opener(ProxyHandler({}), NoRedirect())


def local_service(value, service):
    parsed = urlsplit(value.rstrip("/"))
    if (parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1", service)
            or parsed.username is not None or parsed.password is not None
            or parsed.path or parsed.query or parsed.fragment):
        raise HTTPException(503, "Model service must use an approved local endpoint.")
    return parsed.geturl()
