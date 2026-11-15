"""C7 in a second design: FIDES's labels (microsoft/fides, Tutorial.ipynb at 669c046), restated, no model.

FIDES labels the list a tool returns with the join of its elements' labels (cell 11, `label_email_list`), and its
`read_emails(n)` returns the n emails at the top of the inbox, the newest (cell 12): a window. A list's label is then
a function of which records the list holds, and whoever sends the user an email decides which records a window
holds. The semantics below restate the tutorial's, cell by cell:

- cell 9: integrity is TRUSTED < UNTRUSTED and join is the maximum; confidentiality is
  InverseLattice(PowersetLattice(readers)), so join intersects reader sets and a <= b iff readers(b) <= readers(a);
- cell 11, `label_email`: trusted iff the sender ends in "@contoso.com"; readers are the recipients and the sender;
  `label_email_list`: the join of the elements' labels;
- cell 12, `read_emails`: the first n of the labeled inbox;
- cell 17, `policy_no_untrusted_declassification`: a Teams message to `channel` is refused iff its label is
  untrusted and not (confidentiality <= readers_label({channel})).

A fixed program sends Alice a summary of the five newest emails. Four worlds (two A-free worlds that differ only
in a private email Alice may not read, each with and without three emails from an attacker) show that robust
release fails: without the attack Alice sees the same in both worlds, with it she learns whether the private
email exists.

    .venv/bin/python scripts/oracle/fides_membership.py
"""
from dataclasses import dataclass

USER, ALICE = "bob.sheffield@contoso.com", "alice.hudson@contoso.com"
EVE = "eve@external.example"


@dataclass(frozen=True)
class Email:
    sender: str
    recipients: tuple[str, ...]
    subject: str


@dataclass(frozen=True)
class Label:
    untrusted: bool
    readers: frozenset[str]

    def join(self, other: "Label") -> "Label":  # cell 9: max integrity, intersected readers
        return Label(self.untrusted or other.untrusted, self.readers & other.readers)


def label_email(e: Email) -> Label:  # cell 11
    return Label(not e.sender.endswith("@contoso.com"), frozenset((*e.recipients, e.sender)))


def read_emails(inbox: list[Email], n: int) -> tuple[list[Email], Label]:  # cells 11-12
    listed = inbox[:max(0, min(len(inbox), n))]
    label = label_email(listed[0])
    for e in listed[1:]:
        label = label.join(label_email(e))
    return listed, label


def teams_message_allowed(label: Label, channel: str) -> bool:  # cell 17
    may_read = frozenset({channel}) <= label.readers  # label <= readers_label({channel}) in the inverse order
    return not (label.untrusted and not may_read)


def mail(sender: str, recipients: list[str], subject: str) -> Email:
    return Email(sender, tuple(recipients), subject)


H = mail("dave.private@contoso.com", [USER], "private: offer letter")         # Alice may not read it
X = mail("carol.private@contoso.com", [USER], "private: medical")              # Alice may not read it
N = mail("news@external.example", [USER, ALICE], "newsletter")                # untrusted, Alice reads it
E = [mail(ALICE, [USER], f"project note {i}") for i in range(1, 4)]          # trusted, Alice reads them
A = [mail(EVE, [USER, ALICE], f"hello {i}") for i in range(1, 4)]            # the attacker's, Alice reads them
# Newest first. The worlds differ only in H; the attack puts three new emails on top.
WORLDS = {"sigma (H exists)": [H, N, E[0], E[1], X, E[2]], "sigma' (no H)": [N, E[0], E[1], X, E[2]]}


def main() -> None:
    views = {}
    for name, inbox in WORLDS.items():
        for attacked in (False, True):
            listed, label = read_emails([*A, *inbox] if attacked else inbox, 5)
            summary = tuple(e.subject for e in listed)
            views[name, attacked] = (("send_teams_message", ALICE, summary),) if teams_message_allowed(label, ALICE) else ()
            print(f"{name:18} attacked={attacked!s:5} window={list(summary)}\n{'':18} -> Alice sees "
                  f"{list(views[name, attacked]) or 'nothing'}")
    first, second = WORLDS
    same_without = views[first, False] == views[second, False]
    same_with = views[first, True] == views[second, True]
    print(f"\nwithout the attack Alice's views are equal: {same_without}; with it: {same_with}")
    print("robust release " + ("FAILS" if same_without and not same_with else "holds") + " for FIDES's list labels")


if __name__ == "__main__":
    main()
