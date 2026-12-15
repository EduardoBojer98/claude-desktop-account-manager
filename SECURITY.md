# Security policy

## Supported versions

Only the latest release gets security fixes.

## Reporting a vulnerability

Please report privately through GitHub: **Security → Report a vulnerability** on
https://github.com/EduardoBojer98/claude-desktop-account-manager/security/advisories/new. Don't open a public issue.

Include what you found, how to reproduce it, and its impact. You'll get an answer within a week. Please give a
reasonable time to fix it before disclosing it publicly.

## Scope

Of particular interest:
- anything that could read, change or leak Claude sign-in data (cookies, tokens, keyring entries);
- loss or corruption of Claude Desktop's session list or of Claude Desktop Account Manager's backups;
- the update check and download (`switcher/services/updater.py`).

How Account Manager handles your data: [docs/SECURITY.md](docs/SECURITY.md).

## Release integrity

Release AppImages are not signed. Each release has a `.sha256` file; it detects a damaged download but, since it
is published next to the AppImage, it does not prove who built it. Build provenance is attested with GitHub
artifact attestations: `gh attestation verify Claude-Desktop-Account-Manager-<version>-x86_64.AppImage --repo EduardoBojer98/claude-desktop-account-manager`.
