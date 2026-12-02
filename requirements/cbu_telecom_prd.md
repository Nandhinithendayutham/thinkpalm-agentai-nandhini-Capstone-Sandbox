# PRD - CBU Messaging & Prepaid Billing APIs (v1.2)

Context: the CBU platform lets enterprise customers send SMS to subscribers and charge prepaid
balances. Only bullet / numbered lines below are treated as requirements; this paragraph is context.

## Messaging (SMS Gateway)

- REQ-001: A valid send-SMS request returns a response that includes message_id and status QUEUED.
- REQ-002: The SMS message must not exceed 160 characters.
- REQ-003: Sending an SMS to an unknown subscriber number must be rejected.
- REQ-004: The recipient MSISDN of an SMS must be 10 to 15 digits.
- REQ-005: The delivery status of a sent message can be queried; an unknown message id returns not found.
- REQ-006: Sending an SMS requires a valid bearer token.

## Prepaid billing

- REQ-007: The charge amount must be greater than 0.
- REQ-008: A charge that exceeds the available balance must be rejected with insufficient balance.
- REQ-009: A balance enquiry for a valid subscriber returns the balance and currency.

## Authentication

- REQ-010: Login with invalid credentials must fail.
- REQ-011: The platform should feel fast for enterprise customers.
