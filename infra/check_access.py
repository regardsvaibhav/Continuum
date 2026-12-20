"""Verify live CORS and JWT enforcement without signing in or changing data."""
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from deploy_india import STACK, outputs


def verify(out):
    origin = out["SiteUrl"].rstrip("/")
    for method, path in (("GET", "overview"), ("POST", "evaluate")):
        url = f"{out['ApiUrl']}/v2/{path}"
        headers = {
            "Origin": origin,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        }
        with urlopen(Request(url, headers=headers, method="OPTIONS"), timeout=15) as response:
            if response.headers.get("Access-Control-Allow-Origin") != origin:
                raise RuntimeError("Unexpected allowed origin")
            methods = response.headers.get("Access-Control-Allow-Methods", "").replace(" ", "").split(",")
            allowed = response.headers.get("Access-Control-Allow-Headers", "").lower().replace(" ", "").split(",")
            if method not in methods or not {"authorization", "content-type"}.issubset(allowed):
                raise RuntimeError("Incomplete preflight response")
            print(method, "preflight", response.status)
        try:
            with urlopen(Request(url, headers={"Origin": origin}, method=method), timeout=15):
                raise RuntimeError("Unsigned request unexpectedly succeeded")
        except HTTPError as e:
            if e.code != 401:
                raise
            print(method, "unsigned", e.code)


if __name__ == "__main__":
    verify(outputs(STACK))
