import unittest
from unittest import mock

import wiki_session


class WikiSessionTest(unittest.TestCase):
    def setUp(self):
        wiki_session._logged_in = False

    def test_anonymous_request_passes_through(self):
        with mock.patch.object(wiki_session, "_send", return_value={"query": {}}) as send, \
                mock.patch.object(wiki_session, "_login") as login:
            self.assertEqual(wiki_session.post({"action": "query"}), {"query": {}})
        send.assert_called_once()
        login.assert_not_called()

    def test_gate_denied_logs_in_once_and_resends(self):
        denied = {"error": {"code": "huiji-gate-denied"}}
        with mock.patch.object(wiki_session, "_send", side_effect=[denied, {"query": 1}, denied, {"query": 2}]) as send, \
                mock.patch.object(wiki_session, "_login") as login:
            self.assertEqual(wiki_session.post({"action": "query"}), {"query": 1})
            self.assertEqual(wiki_session.post({"action": "query"}), {"query": 2})
        self.assertEqual(send.call_count, 4)
        login.assert_called_once()

    def test_other_errors_are_returned_untouched(self):
        error = {"error": {"code": "readapidenied"}}
        with mock.patch.object(wiki_session, "_send", return_value=error), \
                mock.patch.object(wiki_session, "_login") as login:
            self.assertEqual(wiki_session.post({"action": "query"}), error)
        login.assert_not_called()

    def test_login_needs_an_account(self):
        with mock.patch.dict("os.environ", {"BOT_USERNAME": "", "EDITOR_USERNAME": ""}):
            with self.assertRaises(RuntimeError):
                wiki_session._login(5)


if __name__ == "__main__":
    unittest.main()
