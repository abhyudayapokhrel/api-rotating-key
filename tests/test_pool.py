import unittest

from keyrotator import InvalidKey, KeyExhausted, KeyPool, KeyState, KeyUnavailable, RateLimited


class KeyPoolTests(unittest.TestCase):
    def test_request_keeps_using_the_successful_key(self) -> None:
        pool = KeyPool(["sk-first", "sk-second"])
        used: list[str] = []

        self.assertEqual(pool.request(lambda key: used.append(key) or "ok"), "ok")
        self.assertEqual(pool.request(lambda key: used.append(key) or "ok"), "ok")
        self.assertEqual(used, ["sk-first", "sk-first"])

    def test_rate_limit_cools_key_and_retries_with_next_key(self) -> None:
        pool = KeyPool(["sk-first", "sk-second"])
        used: list[str] = []

        def call(key: str) -> str:
            used.append(key)
            if key == "sk-first":
                raise RateLimited(60)
            return "ok"

        self.assertEqual(pool.request(call), "ok")
        self.assertEqual(used, ["sk-first", "sk-second"])
        self.assertEqual(
            pool.states(),
            {"sk-***irst": KeyState.COOLING_DOWN, "sk-***cond": KeyState.ACTIVE},
        )

    def test_exhausted_key_rotates_and_records_state(self) -> None:
        self._assert_permanent_failure(KeyExhausted(), KeyState.EXHAUSTED)

    def test_invalid_key_rotates_and_records_state(self) -> None:
        self._assert_permanent_failure(InvalidKey(), KeyState.DEAD)

    def test_unrelated_error_bubbles_without_changing_key_state(self) -> None:
        pool = KeyPool(["sk-first"])

        with self.assertRaises(ConnectionError):
            pool.request(lambda key: (_ for _ in ()).throw(ConnectionError("offline")))

        self.assertEqual(pool.states(), {"sk-***irst": KeyState.ACTIVE})

    def test_no_available_key_raises_without_exposing_key(self) -> None:
        pool = KeyPool(["sk-secret"])

        with self.assertRaises(KeyUnavailable) as error:
            pool.request(lambda key: (_ for _ in ()).throw(InvalidKey()))

        self.assertNotIn("sk-secret", str(error.exception))

    def test_rejects_an_empty_key_list(self) -> None:
        with self.assertRaises(ValueError):
            KeyPool([])

    def _assert_permanent_failure(self, error: Exception, state: KeyState) -> None:
        pool = KeyPool(["sk-first", "sk-second"])

        self.assertEqual(
            pool.request(lambda key: (_ for _ in ()).throw(error) if key == "sk-first" else "ok"),
            "ok",
        )
        self.assertIs(pool.states()["sk-***irst"], state)
