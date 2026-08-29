# Contributing

Small, inspectable contributions are welcome. Keep the default demonstration dependency-free and runnable without network access or an API key.

Before opening a pull request:

1. Run `make check`.
2. Add a negative-path test for every new gate or integration boundary.
3. Do not add real prompts, customer content, credentials, or provider keys to examples or fixtures.
4. Document changed failure behavior and whether output remains suppressed.
5. Keep provider-specific behavior behind the provider protocol.

For security-sensitive findings, follow [SECURITY.md](SECURITY.md) instead of opening a public issue.

