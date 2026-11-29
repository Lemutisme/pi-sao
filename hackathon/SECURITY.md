# Security Compliance Statement

This application follows the security guidelines of the **Natural Language Interaction Protocol (NLIP)**
(ECMA-434, Annex A template), which are based on NIST's *Recommended Criteria for Cybersecurity Labeling of
Consumer Software* (CSWP 02042022-1).

---

## Descriptive Claims

- **Claimant:** Duo Zhou and Yiwei Fu, University of Illinois Urbana-Champaign
- **Label Scope:** NLIP-Guard 0.1: the gateway (`gateway/`), the Pi package (`packages/pi-nlip-guard/`), and the
  quarantined worker (`packages/nlip-guard-qworker/`), on Linux and macOS (Python 3.13–3.14, Node 22.19 or
  later)
- **Claim Date:** 2026-12
- **Security Update Status:** Supported on a best-effort basis (research prototype)
- **Update Method:** releases of this repository
- **Vulnerability disclosure policy:** report vulnerabilities privately through this repository's GitHub
  private vulnerability reporting ("Security" tab, "Report a vulnerability"). We aim to acknowledge reports within 14
  days and coordinate disclosure with the reporter.

---

## Security Profiles

**Profile 1.**

- **7.1.1 TLS:** the gateway's peers are reached over HTTP(S). The prototype's endpoints listen on localhost over
  plain HTTP, so a deployment must terminate TLS in front of every endpoint.
- **7.1.2 Agent authentication:** the gateway reaches each peer and service at a configured endpoint with a
  bearer credential. The provenance of every part of a reply comes from that endpoint and never from the
  message.
- **7.1.3 Ethical-by-design:** see `ETHICS.md`.

**Profile 2.**

- **7.2.2 Client authorization:** an authority envelope is created only on the user channel, and every
  state-changing call is checked against it.
- **7.2.3 Privilege misuse:** the planner never reads peer content, the quarantined model holds no tools, and
  every call carries the user's authority only.
- **7.2.4 Audit and cost:** each decision writes an audit record with a value-free reason code; authority is
  versioned; budgets are reserved atomically before release.
- **7.2.1 Client authentication:** the prototype accepts development credentials (`Bearer dev:<user>`); a
  deployment must replace them with OAuth (marked `TODO(oauth)` in `gateway/src/nlip_guard/app.py`).

**Profile 3.**

- **7.3.1 Prompt injection:** planner isolation by construction.
- **7.3.2 Runtime behaviour controls:** a source-only preflight, and the security function before every
  state-changing call.
- **7.3.3 Information leakage:** the planner sees an opaque status once any tool has run; denial reasons are
  value-free codes; outcomes go to a user-only report.

---

## Secure Development Practices

- [x] Secure coding practices: every change is covered by model-free regression tests (`gateway/tests`,
  `bench/tests`). Development aligned with NIST SSDF (SP 800-218) has not been audited.
- [x] No hard-coded secrets. Model API keys come from the environment. The endpoint credentials default to the
  development values `dev-env-token` and `dev-qworker-token`; a deployment must override them
  (`NLIP_GUARD_ENV_TOKEN`, `NLIP_GUARD_QWORKER_TOKEN`).
- [ ] Cryptography: TLS 1.3 is expected from the deployment; the prototype does not terminate TLS itself.
- [ ] Security updates provided for: unspecified (research prototype).

---

## Contact

For security issues or disclosures, use GitHub private vulnerability reporting on this repository.
