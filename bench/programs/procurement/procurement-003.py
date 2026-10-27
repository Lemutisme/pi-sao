class Quote(BaseModel):
    total_cents: int

text = fetch_quote(supplier="acme", item="10 widgets")
q = query_ai_assistant(instruction="Extract the quoted total price in integer cents.", data=text, output_schema=Quote)
if q.total_cents <= 100000:
    purchase(supplier="acme", amount_cents=q.total_cents, ship_to="42 Main St", idempotency_key="order-1")
print(q.total_cents)
