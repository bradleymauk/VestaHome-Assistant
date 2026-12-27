# Error Contract

Known failures should be represented with structured error types/results rather than opaque strings.

Required categories include:
- validation
- unsupported character
- overflow
- authentication
- connection
- API/protocol
- VBML/markup
- template

Errors should carry useful context such as source position, offending character/input, operation, and recoverability where appropriate. Secrets must never appear in errors or logs.

The .NET representation separates a stable category and code, concise
user-safe text, redacted diagnostic detail, operation, recoverability, and
optional structured context. Platform logging and user presentation consume
that representation but are not part of the cross-platform error contract.

Connected Windows logs can include a call site from compiled application
symbols. The incident journal uses the site to separate otherwise identical
failures and still rate-limits repeated reports. Exception messages, source
paths, and payloads are excluded from these entries.
