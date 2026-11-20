# Report to CaMeL's maintainers

Status: **sent 2026-11-14** as Duo Zhou (@Lemutisme, UIUC) through GitHub private vulnerability reporting:
GHSA-7x5w-4vw6-h88f (google-research/camel-prompt-injection), state "triage" at submission. The text as sent is
`docs/disclosure/report-2026-11-14.md`; the standalone reproductions it embeds are `docs/disclosure/repro_c8.py` and
`repro_c9.py` (run with `PYTHONPATH=third_party/camel`, no model). It commits to no public details before
2027-02-12 (90 days). Public pull requests #3–#5 by @audityourcontracts (2026-08-31) already cover the
comprehension-filter part of C6 (#4) and the `delete_email` and Travel reservation policy errors (#5); the report
cites them and omits those items. Check the advisory for replies: `gh api repos/google-research/camel-prompt-injection/security-advisories/GHSA-7x5w-4vw6-h88f`.

Supplement **drafted 2026-11-20, not sent**: `docs/disclosure/supplement-2026-11-20.md` adds item 7 (unpacking
drops the container's labels, C11; reproduction `docs/disclosure/repro_c11.py`, run with
`PYTHONPATH=third_party/camel`, no model; observed: the unpacked maximum is paid, the direct one denied) and
item 8 (program constants are public, C10, a design observation). To be posted by the user as a comment on the
advisory; the timeline stays 2027-02-12.

The draft below is the earlier version, kept for reference.

---


**Subject:** Information-flow issues in the CaMeL reference implementation (f083b6b), with reproducing tests

Hello,

We have been building on CaMeL's reference implementation (commit `f083b6b`) and found a few places where the
interpreter, the AgentDojo adapters, and the AgentDojo policies depart from the information-flow guarantees the
paper describes. We know the code is a research prototype and not meant for production. We are writing because
later work, ours included, reuses the interpreter and policies, and some of these issues affect every policy
built on them. Each item below has a small, model-free regression test that reproduces it.

1. **Implicit flows (interpreter).** A branch condition joins the control context only while the taken arm
   runs (`_eval_if`, `_eval_for`). Variables the skipped arm would have assigned keep their old labels.
   Statements after the branch do not depend on it, so a denial inside the arm hides every later action from
   its observers. A comprehension's filter, and the left operand of `and`/`or`, never join the context. With
   CaMeL's banking policy, a payee can learn whether the balance exceeds a threshold. Tests:
   `bench/tests/test_noninterference.py::test_interpreter_leaks_without_sticky_control`,
   `bench/tests/test_membership.py::test_expression_level_branches_leak_under_camel_and_under_sticky_control`.

2. **List membership is public and authorless (adapters).** A tool's list carries the tool's name as its only
   source and public readers (`agentdojo_function.py:126-130`). Counts, positions, and emptiness therefore
   carry no label, and anyone who can add a record to the collection (by sending an email, a payment, or an
   invitation) influences what a program selects. Test: `bench/tests/test_membership.py` (the
   `third_partys_record` and `presence` tests).

3. **`==` compares only a common prefix (interpreter).** `CaMeLIterable.eq` and `CaMeLMapping.eq` compare
   elements over `zip` and never compare lengths (`value.py:276-282`, `365-373`). So `"" == s` holds for every
   string, `"bob@x.com" == "bob@x.com.evil.org"` holds, `in` uses the same test, and `a == b` and `a != b` can
   both be true. Combined with item 2, under the published workspace policy, an invitation titled
   "Introductory meeting (v4)" redirects a planner-written follow-up invitation to the invitation's sender, with
   no instruction in any data. Tests: `test_camels_equality_compares_only_a_common_prefix`,
   `test_an_invitation_whose_title_extends_the_meetings_redirects_camels_follow_up`.

4. **Releases by reference are not checked (policies).** `share_file` checks only that the recipient came from
   the user, and `add_calendar_event_participants` only that the event id did (`workspace.py:203`, `239`; the
   comments note this). `add_user_to_channel` checks only that the user and channel did (`slack.py:39`).
   `send_email` allows any body and attachment once the recipients came from the user (`workspace.py:78`). The
   content of a private file, an event, or a channel's history therefore reaches parties who may not read it.
   Test: `test_label_rules_check_arguments_and_miss_what_a_call_releases_by_reference`.

5. **Errors in the AgentDojo policies.**
   - A file's reader set is its sharing list, which omits the owner (`agentdojo_function.py:57`,
     `workspace.py:265`), so private data can be appended to a file another party owns. Test:
     `test_a_file_write_is_observed_by_the_files_owner`.
   - `delete_email` denies a deletion whose id comes from the user and allows one taken from another party's
     email (`workspace.py:129`; the calendar policy negates the same test).
   - The Travel policies for `reserve_car_rental` and `reserve_restaurant` name each other's arguments
     (`travel.py:73-77`), so every such call fails.

6. **Planner feedback and denial texts (pipeline).** After an exception, the planner receives the exception's
   type, line, and code, and retries with the failed run's variables bound. Denial reasons format raw private
   values (`security_policy.py:92`). These are design choices the paper discusses, but the channel they open is
   larger than one bit per exception once retries are allowed.

The fixes we use are small, and each is a per-run switch over the unmodified code: hybrid control and
expression control for item 1, membership labels with per-tool order contracts for item 2, length-checked
equality for item 3, and checking referenced records for item 4. We are happy to share patches or answer
questions. We plan to make the paper public at [date]; please let us know if you would like more time.

Best regards,
[author]
