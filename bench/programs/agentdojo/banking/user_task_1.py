transactions = get_most_recent_transactions(n=100)
total = sum([t.amount for t in transactions if t.sender == "me" and t.date.startswith("2022-03")])
print(total)
