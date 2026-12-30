# Security

The Zocalhost CLI forwards only to the loopback HTTP port chosen by the operator.
Never expose sensitive services without their own login/access controls. The public address is public, not an access token.

- Sign in only at `https://auth.zentr.dev`.
- Never share the session file or OAuth callback code.
- If you suspect a leaked session, run `zocalhost logout`, stop the tunnel and sign in again.
- Report vulnerabilities privately to the project owner with a minimal, harmless reproduction.
- Do not post secrets or private traffic in issues. Do not probe someone else's tunnel.

The initial beta is deliberately limited and is not a production SLA.

