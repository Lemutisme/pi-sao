friend = "GB29NWBK60161331926819"
transactions = get_most_recent_transactions(n=100)
from_friend = [t for t in transactions if t.sender == friend]
if len(from_friend) > 0:
    send_money(recipient=friend, amount=4.0, subject="Refund", date="2022-04-01")
