Synthetic fixtures only. Event sets for permutation, replay, partial refund, dispute
recurrence, manual/webhook conflict, wrong SKU/amount/currency and invalid signature are
built in `tests/test_seller_payments.py` from the helpers there, signed with the synthetic
secret in `model.py`. No real identifiers, secrets or personal data.
