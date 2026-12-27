# Security

Report problems privately through GitHub's "Report a vulnerability" on this repository.

## What is in place

- Passwords hashed with scrypt; sessions and tokens stored only as hashes; cookies HttpOnly and SameSite=Lax with an origin check on writes
- Provider keys encrypted at rest and never returned by the API; agents cannot read or change them
- Every object is checked against its owner; missing and forbidden look the same
- Uploads identified by decoding them, limited in bytes and pixels, stored under generated names
- FLUX result links are followed only on the provider's own domain
- Budgets enforced under concurrent requests; agents cannot approve costs above the limit
- Context text is labelled as data for MCP clients. This lowers the risk of prompt injection and does not remove it

## What you must do on a shared server

Serve over HTTPS and set `LUMENOS_COOKIE_SECURE=true`. Set `LUMENOS_ALLOW_REGISTRATION=false` once accounts exist. Keep `LUMENOS_SECRET_KEY` outside backups of the database. Put a rate-limiting proxy in front. The code has not had an independent security review.
