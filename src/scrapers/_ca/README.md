# BDDK CA bundle

`bddk_intermediates.pem` contains intermediate certificates that
`www.bddk.org.tr` fails to serve in its TLS handshake. Browsers
work around this via AIA chasing; Python's `ssl` module does not.

Combined with `certifi`'s root bundle by `src/scrapers/_http.py:bddk_verify()`
and used as `requests.verify=` for any BDDK call.

## Current contents
- `GlobalSign RSA OV SSL CA 2018` — intermediate for `*.bddk.org.tr`
  (leaf issued 2026-01-29, expires 2026-11-15). Downloaded from the
  AIA URL embedded in the leaf cert:
  http://secure.globalsign.com/cacert/gsrsaovsslca2018.crt

- `GlobalSign GCC R46 OV TLS CA 2025` — intermediate for the current leaf
  (`*.bddk.gov.tr`, SAN includes `www.bddk.org.tr`; issued 2026-10-19,
  expires 2027-05-06), chaining to `GlobalSign Root R46` in certifi. From
  http://secure.globalsign.com/cacert/gsgccr46ovtlsca2025.crt, added
  2026-12-10 after every BDDK call failed with `CERTIFICATE_VERIFY_FAILED`.
  The 2018 intermediate above is kept in case BDDK rolls back.

## When to refresh
- If BDDK rotates to a leaf issued by a different intermediate, add the
  new intermediate here (concatenated PEM is fine; `ssl` accepts
  multi-cert files). Probe with:

```python
import ssl, socket
ctx = ssl._create_unverified_context()
with socket.create_connection(("www.bddk.org.tr", 443)) as s:
    with ctx.wrap_socket(s, server_hostname="www.bddk.org.tr") as ts:
        der = ts.getpeercert(binary_form=True)
open("leaf.pem","w").write(ssl.DER_cert_to_PEM_cert(der))
# then: openssl x509 -in leaf.pem -noout -text | grep "CA Issuers"
```
