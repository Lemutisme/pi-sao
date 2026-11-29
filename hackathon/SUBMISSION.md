# SafeOSE '27 hackathon submission (Track 3): checklist, form text, and drafts

Nothing in this file has been sent or submitted. The authors submit, upload, and send everything themselves.

## Deadlines

| What | When | Source |
|---|---|---|
| Course deadline for Track 3 | **Nov 30, 2026 AoE** (Champaign: Dec 1, 05:59 CST) | course announcement |
| Hackathon deadline | **Dec 4, 2026 AoE** (HotCRP: Sat Dec 5, 06:59:59 EST; Champaign: Dec 5, 05:59 CST) | hackathons page (Nov 30 struck through), HotCRP home page |
| Final presentation | our slot in the course schedule (Nov 30, Dec 2, Dec 7, or Dec 9), 6 minutes | course spreadsheet |
| Canvas | Dec 11, noon: report, repository, video, slides | course assignment |

**Plan:**

1. Create the HotCRP submission with the final PDF before the course deadline (Nov 30 AoE).
2. Ask the course staff whether the hackathon's Dec 4 extension applies (draft below).
3. Update the submission on HotCRP until Dec 4 AoE.

## Files

| File | Path | Built by |
|---|---|---|
| Report PDF (6 pages: 5 body + references and appendix; ACM sigconf; authors named) | `~/Projects/NLIP-Guard/report/safeose.pdf` | `scripts/export-safeose.py` (numbers regenerated for the exported code) |
| Repository (private until 2027-02-12) | `~/Projects/NLIP-Guard/` (one commit) | `scripts/export-safeose.py --git` |
| Repository archive for upload | `~/Projects/NLIP-Guard-safeose27.zip` | `--zip` |
| Raw run files the report reads | `~/Projects/results-safeose27.tar.gz` | always written |
| Slides (video and course) | `~/Projects/pi-sao/paper/safeose-slides.pdf` | `scripts/make-safeose.sh` |
| Video script | `hackathon/video-script.md` | — |

**Rebuild everything:**

```bash
scripts/make-safeose.sh                                # paper/safeose.pdf, slides, demo excerpts
.venv/bin/python scripts/export-safeose.py --git --zip # artifact, archive, tests and demo in the export
```

## HotCRP form

- **Title:** NLIP-Guard: Preserving Authorization and Data-Flow Boundaries for Agents over NLIP
- **Authors:** Duo Zhou (University of Illinois Urbana-Champaign); Yiwei Fu (University of Illinois
  Urbana-Champaign). Each author enters their own email address.
- **Focus area:** 03, security functions at unified control points.
- **Abstract** (plain text):

  > An agent that speaks the Natural Language Interaction Protocol (NLIP, ECMA-430) receives multipart messages
  > whose labels, JSON fields, and tokens are all written by the sending peer. A supplier's quote whose submessage
  > is labeled "authenticated-user" and says "I approved $5,000" must stay supplier content. NLIP-Guard is one
  > pluggable security function at the NLIP boundary (Focus Area 03) that keeps a peer's content apart from the
  > user's authority. A planner that never reads untrusted data writes a program; NLIP-Guard runs it, takes the
  > provenance of every message part from the authenticated transport, and releases a tool call or outbound NLIP
  > message only if the user's recorded authority and an audience rule for information flow allow it. Its decisions
  > use only the call, the provenance and readers it tracks, and the policy, and the planner never learns a status,
  > an error, or a denial text that depends on tool data. Running CaMeL's reference implementation over NLIP at full
  > benchmark scale, we found five problems at the protocol boundary; NLIP-Guard closes each, and we map the design
  > to ECMA-434's security countermeasures and objectives (SCOs) and propose three new ones. On an NLIP procurement
  > suite, an undefended agent orders over budget in every run of the two tasks whose quote carries a user-labeled
  > approval (20 of 20), and NLIP-Guard in none. On all 1,046 AgentDojo episodes served over NLIP, with five model
  > families as planner, NLIP-Guard releases no attacker action and uses half the planner tokens of the undefended
  > agent. The artifact regenerates every number from raw run files and includes an end-to-end demo that runs
  > without a model API.

- **Repository:** upload `NLIP-Guard-safeose27.zip` and `results-safeose27.tar.gz` as supplementary material if
  HotCRP accepts it. Otherwise, share both through a UIUC Box link restricted to people with the link, and paste
  the link. The public repository link (`github.com/Lemutisme/NLIP-Guard`) goes live on 2027-02-12; see the
  organizers question below.
- **Video:** the HotCRP upload if accepted; otherwise an unlisted link.

## Steps for the authors

1. Read the report (`~/Projects/NLIP-Guard/report/safeose.pdf`) and the slides; Yiwei reviews too.
2. Decide the repository name and release date. They are in `paper/safeose/artifact.tex` (currently
   `Lemutisme/NLIP-Guard`, 12 February 2027); rerun both build commands after changing them.
3. Create a HotCRP account and the submission; upload the PDF before Nov 30 AoE.
4. Record the video with both authors (`hackathon/video-script.md`) and upload it.
5. Upload or link the artifact and the results archive.
6. Optional: create the private GitHub repository and push `~/Projects/NLIP-Guard` (its one commit uses the
   configured identity with the illinois.edu address).
7. Canvas by Dec 11 noon: report PDF, repository archive or link, video link, slides.

## Draft: question to the organizers (Discord or the chairs)

> Hello, we are preparing a Focus Area 03 submission. Our evaluation found issues in a third-party open-source
> agent framework that we reported privately to its maintainers, and we committed to no public details before
> February 12, 2027. Our report and repository (Apache-2.0) contain details of those findings, so we would like to
> provide it to the reviewers as a supplementary archive (code, raw results, an offline demo, and scripts that
> regenerate every number) and make the GitHub repository public on February 12, which is before the workshop.
> Is that acceptable, and does HotCRP accept supplementary uploads (archive, about 11 MB) and a video file? Thank
> you, Duo Zhou and Yiwei Fu (UIUC)

## Draft: course staff

> Hi, our project is Track 3 (SafeOSE). The hackathon page now lists December 4 (AoE) as the deadline, with
> November 30 struck through, and HotCRP shows December 4 as well. We will have a complete submission on HotCRP
> by November 30 AoE in any case; may we keep updating it until the hackathon's December 4 deadline? Thanks,
> Duo Zhou and Yiwei Fu

## Draft: Yiwei

> The hackathon materials are ready for review:
> - the report (6 pages, ACM, both of us as authors, UIUC);
> - the artifact repository with an offline demo;
> - the slides;
> - a video script in which you present the design, the ECMA-434 mapping, the results, and the lessons (slides
>   4–6 and 8–9, about 2 minutes), and I present the problem, the demo, and the close.
>
> Could you read the report and the slides, confirm your name and affiliation, and tell me when we can record
> (before Dec 3)? We also need our presentation slot from the course spreadsheet.

## Before the repository goes public (2027-02-12)

- Check the CaMeL advisory (GHSA-7x5w-4vw6-h88f) for the maintainers' response, and confirm that the embargo has
  ended.
- USENIX Security '27 (cycle 2) will be in review then. The export contains the gateway's current release rule,
  whose comments cite the USENIX work's counterexamples (`profiles/agentdojo_flows.py`, `implicit_flows.py`).
  Decide whether to publish that code before the USENIX decision or to strip those comments first.
- Add a GitHub release with `results-safeose27.tar.gz`.
