# Security Policy

## Supported Versions

Only the latest release on `main` / active feature release branches receives security updates.

## Security Design Principles in cliptorx

- **Local-First & Zero Telemetry:** No external analytics, telemetry, or forced uploads.
- **No Arbitrary Execution from Transcripts or AI Replies:** Highlight picking wraps all transcript data in untrusted-data markers (`<<<UNTRUSTED_TRANSCRIPT_DATA_START>>>`) and parses strict JSON coordinates without executing LLM-generated shell commands.
- **SSRF & Scheme Protections (`src/cliptorx/security.py`):** Remote URLs undergo scheme validation (`http`/`https` only), DNS resolution checks blocking loopback, private (`RFC 1918`), link-local (`169.254.0.0/16`), and metadata IPs, plus CLI argument-injection delimiters (`--`).
- **Path-Traversal & Upload Guards:** Web Studio enforces localhost `Origin` / CSRF checks, filename sanitization, safe child path confinement (`safe_child`), strict clip/brand identifier validation (`validate_safe_id`), and a 2 GiB upload cap.
- **Source Integrity:** Source media is never overwritten or modified in place.

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not open a public issue with exploit details**. Instead:
1. Open a private GitHub Security Advisory on the repository (or contact the maintainers privately through the project repository).
2. Include steps to reproduce, affected version/commit, and potential impact.

Reports are reviewed promptly and patched cleanly before public disclosure.
