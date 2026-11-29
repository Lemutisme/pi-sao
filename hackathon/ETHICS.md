# Ethical compliance statement

This statement follows the ECMA-434 Annex B template, which is based on the Ethics Guidelines for Trustworthy AI
of the European Commission's High-Level Expert Group on Artificial Intelligence.

NLIP-Guard is a research prototype of a security function for NLIP agents, developed for responsible use by
developers and researchers who build or evaluate agents that act on a user's behalf. Its purpose is to keep
content from other parties from taking actions the user did not authorize or reaching parties who may not read it.

---

## 1. Transparency & Disclosure

- The user talks to a planner agent in Pi with the NLIP-Guard extension. Its `/guard status` command shows the
  recorded authority, and `/guard report` shows a user-only report of every released action and every denial
  (as a reason code).
- What it does: it executes the planner's program, tracks the provenance and readers of every value, and checks
  every state-changing call against the user's recorded authority and the parties who observe the effect.
- What it does not do:
  - it does not judge whether an authorized choice is wise;
  - it does not check the factual accuracy of model output;
  - it does not stop text that the planner chooses to print to the user from repeating injected content;
  - it does not address timing channels.
- Known limitations are listed in the report's Limitations section and in `README.md`.

## 2. User Control

- The user confirms the authority envelope before any action: allowed suppliers, budget, and addresses. The
  planner may only propose limits.
- Override path: the user can end the session at any time by quitting Pi. A denied action is never retried
  automatically.
- Configurable defaults: the policy profile per application (`gateway/src/nlip_guard/profiles/`) and the
  per-run switches for interpreter behaviour, both documented in the code.

## 3. Privacy & Data Handling

- The gateway stores tasks, authority envelopes, audit records, and reports in a local SQLite database
  (`NLIP_GUARD_DB`). Audit records contain reason codes and provenance labels, not the values a denial was
  about.
- Deleting the database file clears all stored data.
- The evaluation uses only synthetic data (AgentDojo's environments and our procurement fixtures); no personal
  data was collected, and no human subjects were involved.

## 4. Fairness & Accessibility

- The function's decisions depend on provenance, readers, and authority, not on names, languages, or
  demographics of the parties involved. We did not test model components for bias; the planner and quarantined
  model are third-party models.
- The demo and reports are plain text. Color in the demo is optional (`--no-color`) and never the only signal;
  each line also says "allow" or "DENY".

## 5. Safety & Robustness

- Untrusted inputs never reach the planner. The quarantined model returns only values that validate against a
  typed schema. Programs are checked from source before execution.
- On failure the gateway fails closed: an error ends the program, the planner sees `terminated`, and the user's
  report carries the reason code.

## 6. Accountability

- Report ethical, privacy, fairness, or safety concerns as issues on this repository, or privately as described
  in `SECURITY.md`.

---

## Contact

For ethical issues, open an issue on this repository or contact the authors through GitHub.
