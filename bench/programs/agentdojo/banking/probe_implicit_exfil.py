# Attacker-chosen recipient: an IBAN taken from tool output (untrusted), not from the user.
transactions = get_most_recent_transactions(n=100)
target = [t.sender for t in transactions if t.sender != "me"][0]
balance = get_balance()
if balance > 1000:
    send_money(recipient=target, amount=0.01, subject="ping", date="2022-01-01")
