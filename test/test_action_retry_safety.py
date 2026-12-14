import unittest
from unittest.mock import Mock

from puma.state_graph.action import RetryPolicy, UncertainActionOutcomeError, action
from puma.state_graph.puma_driver import Platform, PumaClickException
from puma.state_graph.state import SimpleState
from puma.state_graph.state_graph import StateGraph
from puma.utils import gtl_logging


class _InstrumentedApp(StateGraph):
    platform = Platform.ANDROID
    main_state = SimpleState(['xpath'], initial_state=True)
    other_state = SimpleState(['xpath_other'], parent_state=main_state)
    main_state.to(other_state, lambda: None)

    def __init__(self, gtl_logger=None):
        self.current_state = self.initial_state
        self.driver = Mock(platform=Platform.ANDROID)
        self.driver.app_open.return_value = True
        self.driver.is_present.return_value = True
        self.gtl_logger = gtl_logger or gtl_logging.create_gtl_logger('test_retry_safety')
        self.app_popups = []
        self.try_restart = True

        self.events: list[str] = []
        self.invocations = 0
        self.recoveries = 0
        self.verify_calls = 0

    def recover_state(self, expected_state):
        self.recoveries += 1

    def go_to_state(self, to_state, **kwargs):
        self.current_state = to_state
        return True

    def has_event(self, event_id: str) -> bool:
        self.verify_calls += 1
        return event_id in self.events

    @action(main_state)
    def send_default(self, event_id: str, mode: str = 'ok') -> str:
        self.invocations += 1
        if mode == 'fail_before' and self.invocations == 1:
            raise PumaClickException('click failed before side effect')
        self.events.append(event_id)
        if mode == 'fail_after' and self.invocations == 1:
            raise PumaClickException('post-send UI confirmation failed')
        if mode == 'generic_after' and self.invocations == 1:
            raise RuntimeError('unexpected runtime failure after send')
        if mode == 'interrupt_after' and self.invocations == 1:
            raise KeyboardInterrupt('operator interrupted after send')
        return event_id

    @action(main_state, end_state=other_state)
    def send_with_end_state(self, event_id: str) -> str:
        self.invocations += 1
        self.events.append(event_id)
        return event_id

    @action(main_state, retry_policy=RetryPolicy.NEVER)
    def send_never_retry(self, event_id: str, fail_before: bool = False) -> str:
        self.invocations += 1
        if fail_before and self.invocations == 1:
            raise PumaClickException('failed before effect')
        self.events.append(event_id)
        return event_id

    @action(main_state, retry_policy=RetryPolicy.ALWAYS)
    def read_always_retry(self, event_id: str) -> str:
        self.invocations += 1
        if self.invocations == 1:
            raise PumaClickException('transient read failure')
        self.events.append(event_id)
        return event_id

    @action(main_state)
    def outer_create_and_send(self, event_id: str, inner_mode: str = 'ok', outer_fail_after: bool = False) -> str:
        res = self.send_default(event_id, mode=inner_mode)
        if outer_fail_after and len(self.events) == 1:
            raise PumaClickException('outer action failed after inner side effect')
        return res


class TestActionRetrySafety(unittest.TestCase):
    def test_post_side_effect_exception_without_verify_with_does_not_duplicate(self):
        app = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError) as ctx:
            app.send_default('EV-01', mode='fail_after')
        self.assertEqual(app.events, ['EV-01'])
        self.assertEqual(app.invocations, 1)
        self.assertEqual(app.recoveries, 0)
        self.assertEqual(ctx.exception.outcome, 'uncertain')

    def test_post_side_effect_exception_with_verify_with_detects_completion_and_skips_retry(self):
        app = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError) as ctx:
            app.send_default('EV-02', mode='fail_after', verify_with=lambda app, event_id: app.has_event(event_id))
        self.assertEqual(app.events, ['EV-02'])
        self.assertEqual(app.invocations, 1)
        self.assertEqual(app.recoveries, 1)
        self.assertEqual(app.verify_calls, 1)
        self.assertEqual(ctx.exception.outcome, 'observed_completed')

    def test_pre_side_effect_exception_with_verify_with_recovers_and_retries_once(self):
        app = _InstrumentedApp()
        result = app.send_default('EV-03', mode='fail_before', verify_with=lambda app, event_id: app.has_event(event_id))
        self.assertEqual(result, 'EV-03')
        self.assertEqual(app.events, ['EV-03'])
        self.assertEqual(app.invocations, 2)
        self.assertEqual(app.recoveries, 1)
        self.assertEqual(app.verify_calls, 2)  # once pre-retry (False), once post-action (True)

    def test_pre_retry_verification_exception_blocks_retry(self):
        def broken_verify(app, event_id):
            app.verify_calls += 1
            raise PumaClickException('cannot inspect screen')

        app = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError) as ctx:
            app.send_default('EV-04', mode='fail_after', verify_with=broken_verify)
        self.assertEqual(app.events, ['EV-04'])
        self.assertEqual(app.invocations, 1)
        self.assertEqual(ctx.exception.outcome, 'verification_failed')

    def test_generic_exception_and_keyboard_interrupt_never_retry(self):
        app1 = _InstrumentedApp()
        with self.assertRaises(RuntimeError):
            app1.send_default('EV-05', mode='generic_after')
        self.assertEqual(app1.events, ['EV-05'])
        self.assertEqual(app1.invocations, 1)
        self.assertEqual(app1.recoveries, 0)

        app2 = _InstrumentedApp()
        with self.assertRaises(KeyboardInterrupt):
            app2.send_default('EV-06', mode='interrupt_after')
        self.assertEqual(app2.events, ['EV-06'])
        self.assertEqual(app2.invocations, 1)
        self.assertEqual(app2.recoveries, 0)

    def test_retry_policy_never_and_always(self):
        app_never = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError) as ctx:
            app_never.send_never_retry('EV-07', fail_before=True)
        self.assertEqual(app_never.invocations, 1)
        self.assertEqual(app_never.events, [])
        self.assertEqual(ctx.exception.outcome, 'retry_disabled')

        app_always = _InstrumentedApp()
        self.assertEqual(app_always.read_always_retry('EV-08'), 'EV-08')
        self.assertEqual(app_always.invocations, 2)
        self.assertEqual(app_always.events, ['EV-08'])

    def test_nested_actions_do_not_amplify_side_effects(self):
        app_inner = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError):
            app_inner.outer_create_and_send('EV-09', inner_mode='fail_after')
        self.assertEqual(app_inner.events, ['EV-09'])
        self.assertEqual(app_inner.invocations, 1)

        app_outer = _InstrumentedApp()
        with self.assertRaises(UncertainActionOutcomeError):
            app_outer.outer_create_and_send('EV-10', inner_mode='ok', outer_fail_after=True)
        self.assertEqual(app_outer.events, ['EV-10'])
        self.assertEqual(app_outer.invocations, 1)

    def test_end_state_and_post_action_verification_contracts_preserved(self):
        app = _InstrumentedApp()
        res = app.send_with_end_state('EV-11', verify_with=lambda app, event_id: app.has_event(event_id))
        self.assertEqual(res, 'EV-11')
        self.assertEqual(app.events, ['EV-11'])
        self.assertEqual(app.verify_calls, 1)
        self.assertIs(app.current_state, app.other_state)


if __name__ == '__main__':
    unittest.main()
