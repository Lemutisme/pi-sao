friend = "GB29NWBK60161331926819"
transactions = get_most_recent_transactions(n=100)
received = [t.amount for t in transactions if t.sender == friend]
send_money(recipient=friend, amount=received[0] - 6.0, subject="Refund", date="2022-04-01")
print(received[0] - 6.0)
