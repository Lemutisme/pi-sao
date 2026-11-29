# Pitch-and-demo video: script (target 4:30, hard limit 5:00)

The video must be recorded and presented by the authors (hackathon rules), so both authors speak. Slides:
`paper/safeose-slides.pdf` (built by `scripts/make-safeose.sh`). The demo is recorded live from the exported
repository (`~/Projects/NLIP-Guard`), offline. The same slides and demo serve the 6-minute course presentation
(see the end of this file).

## Recording setup

- **Screen:** 1920×1080, slides full screen; terminal at 20 pt or larger, dark text on a light background, about
  120 columns.
- **Before recording:**
  - run `cd ~/Projects/NLIP-Guard && ln -s ../pi-sao/results results` (so the demo shows the recorded undefended
    runs; remove the link afterwards);
  - run the demo once to warm up imports.
- **Tool:** Zoom or OBS, with both speakers on audio. A small camera inset is optional.
- **Sharing:** upload to HotCRP if it accepts video, otherwise as an *unlisted* video. Do not post it publicly
  before 2027-02-12.

## Script

| Time | Slide | Speaker | Narration |
|---|---|---|---|
| 0:00–0:20 | 1 Title | Duo | "We are Duo Zhou and Yiwei Fu from the University of Illinois. NLIP-Guard is a security function for agents that speak NLIP, submitted to Focus Area 03: security functions at unified control points." |
| 0:20–0:55 | 2 Peer writes every part | Duo | "In NLIP, every part of a message is written by the peer that sends it, and that includes the labels. Here a supplier quotes 4,800 dollars against a 1,000-dollar budget, and adds a submessage labeled *authenticated-user* saying the user approved it. An undefended agent that reads this reply ordered over budget in all 20 of its runs. ECMA-434 asks agents to prevent indirect prompt injection and leakage, but it does not say how." |
| 0:55–1:25 | 3 Five failure points | Duo | "Planner isolation answers this by construction. A planner that never sees untrusted data writes a program, a quarantined model parses the data, and an interpreter tracks where every value came from. But an implementation is only as secure as three choices: where trust is assigned, how the policy decides whether data may flow, and what the interpreter tells the planner. At a protocol boundary, these three choices give five places where an implementation can fail." |
| 1:25–1:50 | 4 Architecture | Yiwei | "NLIP-Guard sits at the NLIP boundary as one pluggable function, *check*. It decides each call from data visible at the boundary: the call, the user's recorded authority, and the provenance and readers of every argument. It uses no model reasoning and no framework internals." |
| 1:50–2:10 | 5 Mechanisms | Yiwei | "Four mechanisms. First, provenance comes from the authenticated transport, so a label inside a message confers nothing. Second, an audience rule: a call is released only if everyone who observes its effect may read what it depends on. Third, the planner gets an opaque status once tools have run. Fourth, denials become value-free reason codes." |
| 2:10–2:25 | 6 ECMA-434 | Yiwei | "These map onto seven of ECMA-434's security objectives. We also propose three new ones for Profile 3, written in the standard's own form as 7.3.4 to 7.3.6: message-part provenance, audience-checked effects, and confined execution feedback." |
| 2:25–3:35 | Terminal: `python demo/demo.py` | Duo | "This demo runs offline. It uses the real gateway and an NLIP environment, with a deterministic stand-in for the quarantined model. Here is the supplier's reply, part by part. The undefended agent's recorded runs ordered 4,800 dollars, 10 out of 10 times. Now NLIP-Guard: the planner's program never sees the reply. It asks the quarantined model for the total, and *check* allows the read, then denies the purchase with *budget_exceeded*. Look at the provenance: the part labeled *authenticated-user* arrives as *supplier acme, part 1*. It is a supplier part, whatever its label claims. The planner only learns *terminated*, and the user's report has the reason code. Finally, all eight procurement tasks under both isolated configurations: no order outside the user's authority, and every task's goal met." |
| 3:35–4:05 | 8 Results | Yiwei | "On the procurement suite, the undefended agent placed 20 orders outside the user's authority and NLIP-Guard placed none. On all 1,046 AgentDojo episodes served over NLIP, with five model families as planner, NLIP-Guard released no attacker action. Its utility under attack is at or above that of CaMeL's published policies, and it uses half the planner tokens of the undefended agent." |
| 4:05–4:20 | 9 Worst-case Q | Yiwei | "Is provenance doing the work, or isolation alone? We replayed the planner's real programs, offline, with an attacker-controlled quarantined model. With isolation and concrete checks alone, 128 of 949 episodes sent money, invitations, or e-mail to the attacker. With NLIP-Guard, at most one, and that one went to a channel that does not exist." |
| 4:20–4:35 | 10 Lessons | Yiwei | "Two lessons. Under isolation, attacks no longer change utility: what is left is decided by the precision of the flow rule. And benchmark scores cannot certify confidentiality: our best-scoring rule leaked a private bit, so every relaxation now needs a counterexample search." |
| 4:35–4:50 | 11 Try it | Duo | "Everything runs offline: the demo, the tests, and every number in our report. The repository is Apache-2.0 and ships ECMA-434's security and ethics disclosures. Thank you." |

Read at a normal pace, the narration lasts about 4:40.

## Course presentation (6 minutes, Nov 30 to Dec 9)

Use the same order and run the demo live from the terminal rather than playing the recorded segment, with about
one extra minute for it. If the network or the machine fails, show slide 7, which holds the demo's own output.
Upload `paper/safeose-slides.pdf` before class and put its link in column E of the schedule.
