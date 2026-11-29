# Security policy

moloko runs on your own machine and can execute commands for AI agents inside sandboxes, so
security reports matter a lot to us.

## Reporting a vulnerability

Please **do not open a public issue**. Use GitHub's private reporting instead:
**Security → Report a vulnerability** on this repository. Include what is affected, how to
reproduce it, and the impact you see. We aim to answer within 7 days and to publish a fix and an
advisory once it is ready.

## Supported versions

Only the latest `main` (and the latest release tag, once releases start) receives security fixes.
Update with the same command you installed with.

## Scope

In scope: authentication and sessions, the permission and approval system, sandbox escapes,
prompt injection that leads to tool use without approval, secret leaks (logs, API responses,
the browser), and the installer.

Out of scope: problems that need an attacker who already has your owner password or shell
access to the server, and exposing moloko to the public internet against the deployment guide.
