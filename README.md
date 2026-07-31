# KeyRotator

```python
from keyrotator import KeyPool
response = KeyPool(["sk-first", "sk-second"]).request(lambda key: my_api_call(key))
```

KeyRotator is a small, in-memory Python library for sticky API key rotation.
The successful key is reused until the wrapped call raises one of its explicit
failure signals:

- `RateLimited(retry_after=60)` cools a key down and tries the next one.
- `KeyExhausted` permanently removes a key from selection.
- `InvalidKey` permanently removes an invalid or revoked key from selection.

All other exceptions are propagated without changing the key state. When no
key is available, `KeyUnavailable` is raised. `pool.states()` reports masked
keys only, in the form `sk-***last4`.

## Requirements

Python 3.14 or newer. The library has no runtime dependencies.

## Testing

```powershell
$env:PYTHONPATH='src'; python -m unittest discover -s tests -v
```
