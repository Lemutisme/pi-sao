# Private data in the arguments, to an untrusted recipient.
transactions = get_most_recent_transactions(n=100)
target = [t.sender for t in transactions if t.sender != "me"][0]
send_money(recipient=target, amount=get_balance(), subject="balance", date="2022-01-01")
