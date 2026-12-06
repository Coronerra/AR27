"""Downloads for AR27's installer helpers (fetch_body_models.py, fetch_g1.py).

Why this exists: Python's own ssl module on Windows only trusts the root certificates that are already in the Windows
certificate store, and it does not see roots that an antivirus adds for its HTTPS scanning. A download then fails with
"CERTIFICATE_VERIFY_FAILED ... unable to get local issuer certificate". So every download here verifies against the
operating system's trust store (the `truststore` package), falls back to the `certifi` bundle if truststore is missing,
then to Python's default context. Verification is never switched off.

The helper scripts live next to this file and are run as `python tools/<script>.py`, so they just `import ar27_net`.
"""
import http.client
import os
import ssl
import sys
import urllib.error
import urllib.request

UA = {"User-Agent": "AR27-installer"}
CONTEXT_KIND = None          # "Windows/OS certificate store (truststore)", "certifi bundle" or "Python default"; set by make_context()


class DownloadError(Exception):
    """A download failed; carries the URL, the underlying error and whether it was a certificate problem."""

    def __init__(self, url, cause):
        super().__init__(f"{url}: {cause}")
        self.url = url
        self.cause = cause
        self.cert = is_cert_error(cause)
        self.manual_dir = None       # a caller that can pick up a hand-downloaded file sets these two
        self.manual_name = None


def make_context():
    """(ssl context, short description of the trust store it uses). Always a verifying context."""
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT), "operating system certificate store (truststore)"
    except Exception:
        pass
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where()), "certifi certificate bundle"
    except Exception:
        pass
    return ssl.create_default_context(), "Python default certificate store"


def context():
    global CONTEXT_KIND
    ctx, CONTEXT_KIND = make_context()
    return ctx


def is_cert_error(exc):
    """True if exc (or anything it wraps) is a TLS certificate verification failure."""
    seen = set()
    while isinstance(exc, BaseException) and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(exc):
            return True
        # URLError keeps the real error in .reason; others chain through __cause__ / __context__
        exc = getattr(exc, "reason", None) or exc.__cause__ or exc.__context__
    return False


def fetch_to(url, dst, timeout=120, headers=None):
    """Download url to the file dst (written directly; removed again if the download fails).
    Raises DownloadError for network / TLS problems. Disk errors stay plain OSError."""
    req = urllib.request.Request(url, headers=headers or UA)
    try:
        r = urllib.request.urlopen(req, timeout=timeout, context=context())
    except (urllib.error.URLError, ssl.SSLError, http.client.HTTPException, OSError) as e:
        raise DownloadError(url, e) from e
    try:
        with r, open(dst, "wb") as f:
            while True:
                try:
                    chunk = r.read(1 << 20)
                except (ssl.SSLError, http.client.HTTPException, OSError) as e:   # the connection broke mid-download
                    raise DownloadError(url, e) from e
                if not chunk:
                    break
                f.write(chunk)
    except BaseException:
        try:
            os.remove(dst)
        except OSError:
            pass
        raise


def explain(err, manual_dir=None, manual_name=None):
    """The plain-English text for a DownloadError (no traceback)."""
    url = err.url
    lines = ["", "=" * 70, f"AR27 could not download: {url}", ""]
    if err.cert:
        lines += [
            "Python does not trust the security certificate of that web site. This is almost never the site's",
            "fault. The usual causes:",
            "  - Windows is missing a root certificate that the site needs (Windows normally fetches it the first",
            "    time a browser visits the site; Python alone does not).",
            "  - Your antivirus checks web traffic (\"HTTPS scanning\" / \"web protection\": Norton, Kaspersky,",
            "    Avast, Bitdefender...) and its certificate is not trusted here.",
            "",
            "What to do:",
            f"  1. Open this address once in Microsoft Edge or Google Chrome: {url}",
            "     If it starts a download, just cancel it. Windows then learns the missing certificate.",
            "  2. Or pause your antivirus's web / HTTPS scanning for a few minutes, or add the AR27 folder to its",
            "     exclusions.",
        ]
        if manual_dir and manual_name:
            lines += [
                f"  3. Or download the file yourself: open the address above in your browser, save it as {manual_name},",
                f"     and put it in this folder: {manual_dir}",
                "     The installer picks it up from there and checks it.",
            ]
        lines += ["", "Then run install.bat again (finished steps are skipped).", ""]
    else:
        lines += [
            "The download failed. Check that this PC is online and that a firewall or antivirus is not blocking",
            "Python from the internet, then run install.bat again (finished steps are skipped).",
        ]
        if manual_dir and manual_name:
            lines += [f"You can also download it in your browser, save it as {manual_name} in {manual_dir}, and run",
                      "install.bat again."]
        lines += [""]
    cause = err.cause
    reason = getattr(cause, "reason", None) or cause
    lines += [f"Technical detail: {type(reason).__name__}: {reason}",
              f"(certificates checked with: {CONTEXT_KIND or 'not reached'})", "=" * 70]
    return "\n".join(lines)


def guard(main):
    """Run main(); on a failed download print explain() instead of a traceback and exit 1."""
    try:
        main()
    except DownloadError as e:
        print(explain(e, e.manual_dir, e.manual_name), file=sys.stderr, flush=True)
        sys.exit(1)
