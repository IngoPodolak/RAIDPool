# Security / Sicherheit

RAIDPool has direct access to your disks and – if you enable share links – a web server reachable from the
internet. Please report security issues **privately** via
[GitHub Security Advisories](https://github.com/IngoPodolak/RAIDPool/security/advisories/new), not as a
public issue.

RAIDPool hat direkten Zugriff auf deine Festplatten und – bei eingeschalteten externen Links – einen aus dem
Internet erreichbaren Webserver. Sicherheitslücken bitte **nicht öffentlich**, sondern über
[GitHub Security Advisories](https://github.com/IngoPodolak/RAIDPool/security/advisories/new) melden.

## Design notes

- The management UI is only reachable through Home Assistant ingress (HA login).
- Share links are served by a separate server that only knows the link pages (no management functions).
  Links use random 144-bit tokens, optional HA login (OAuth) or per-link password (PBKDF2), rate limiting,
  CSRF protection, a strict Content-Security-Policy, and downloads are served as attachments in a sandbox.
- Share links are **off by default**.
- `read_only: true` is the default; nothing on the disks is changed until it is switched off.
