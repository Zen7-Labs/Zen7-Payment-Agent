import unittest

from authorization import (
    ACTION,
    RESOURCE,
    AuthorizationError,
    payment_request_hash,
    sign_grant,
    verify_payment_grant,
)


class PaymentAuthorizationTests(unittest.TestCase):
    secret = "test-secret"
    request = {
        "message": "Pay order 42",
        "user_id": "user-7",
        "owner_wallet_address": "0x1234",
        "payment_info": {"amount": "5.00", "currency": "USDC"},
    }

    def grant(self, **changes):
        claims = {
            "version": 1,
            "subject": self.request["user_id"],
            "action": ACTION,
            "resource": RESOURCE,
            "request_hash": payment_request_hash(**self.request),
            "expires_at": 2_000_000_000,
            "nonce": "approval-42",
        }
        claims.update(changes)
        claims["signature"] = sign_grant(claims, self.secret)
        return claims

    def verify(self, grant):
        return verify_payment_grant(
            grant,
            secret=self.secret,
            now=1_900_000_000,
            **self.request,
        )

    def test_accepts_grant_bound_to_exact_request(self):
        self.assertEqual(self.verify(self.grant()), "approval-42")

    def test_rejects_missing_grant(self):
        with self.assertRaisesRegex(AuthorizationError, "required"):
            self.verify(None)

    def test_rejects_changed_payment_details(self):
        request = dict(self.request)
        request["payment_info"] = {"amount": "500.00", "currency": "USDC"}
        with self.assertRaisesRegex(AuthorizationError, "does not match"):
            verify_payment_grant(
                self.grant(),
                secret=self.secret,
                now=1_900_000_000,
                **request,
            )

    def test_rejects_changed_user(self):
        request = dict(self.request)
        request["user_id"] = "another-user"
        with self.assertRaisesRegex(AuthorizationError, "subject"):
            verify_payment_grant(
                self.grant(),
                secret=self.secret,
                now=1_900_000_000,
                **request,
            )

    def test_rejects_expired_grant(self):
        with self.assertRaisesRegex(AuthorizationError, "expired"):
            self.verify(self.grant(expires_at=1_800_000_000))

    def test_rejects_forged_signature(self):
        grant = self.grant()
        grant["signature"] = "0" * 64
        with self.assertRaisesRegex(AuthorizationError, "signature"):
            self.verify(grant)


if __name__ == "__main__":
    unittest.main()
