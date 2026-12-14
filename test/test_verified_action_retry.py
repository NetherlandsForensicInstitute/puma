import unittest
from unittest.mock import Mock

from puma.state_graph.action import action
from puma.state_graph.puma_driver import Platform, PumaClickException
from puma.state_graph.state import SimpleState
from puma.state_graph.state_graph import StateGraph


class _App(StateGraph):
    platform = Platform.ANDROID
    home = SimpleState(['home'], initial_state=True)

    def __init__(self):
        self.current_state = self.initial_state
        self.gtl_logger = Mock()
        self.events = []
        self.confirmation_visible = False
        self.attempts = 0
        self.failure = PumaClickException('action response lost')

    def go_to_state(self, to_state, **kwargs):
        self.current_state = to_state
        return True

    def recover_state(self, expected_state):
        self.confirmation_visible = False

    @action(home)
    def record(self, event: str, fail_before: bool = False) -> str:
        self.attempts += 1
        if fail_before and self.attempts == 1:
            raise self.failure
        self.events.append(event)
        self.confirmation_visible = True
        if self.attempts == 1:
            raise self.failure
        return event


class TestVerifiedActionRetry(unittest.TestCase):
    def test_completed_action_is_not_replayed(self):
        app = _App()
        verifier = Mock(side_effect=lambda event: event in app.events)

        with self.assertRaises(PumaClickException) as raised:
            app.record('MSG-001', verify_with=verifier)

        self.assertEqual(app.events, ['MSG-001'])
        self.assertIs(raised.exception, app.failure)
        verifier.assert_not_called()

    def test_failed_action_leaves_confirmation_available_to_the_caller(self):
        app = _App()

        def verify():
            return app.confirmation_visible

        with self.assertRaises(PumaClickException):
            app.record('MSG-001', verify_with=verify)

        self.assertEqual(app.events, ['MSG-001'])
        self.assertTrue(app.confirmation_visible)

    def test_false_negative_cannot_trigger_a_replay(self):
        app = _App()

        with self.assertRaises(PumaClickException):
            app.record('MSG-001', verify_with=lambda: False)

        self.assertEqual(app.events, ['MSG-001'])

    def test_failing_verifier_cannot_mask_the_action_exception(self):
        app = _App()
        verifier = Mock(side_effect=RuntimeError('confirmation unavailable'))

        with self.assertRaises(PumaClickException) as raised:
            app.record('MSG-001', verify_with=verifier)

        self.assertEqual(app.events, ['MSG-001'])
        self.assertIs(raised.exception, app.failure)
        verifier.assert_not_called()

    def test_legacy_call_without_verifier_still_retries(self):
        app = _App()
        self.assertEqual(app.record('MSG-001', fail_before=True), 'MSG-001')
        self.assertEqual(app.events, ['MSG-001'])
        self.assertEqual(app.attempts, 2)
