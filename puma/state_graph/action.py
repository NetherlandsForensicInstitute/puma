import inspect
from enum import Enum
from typing import Callable, OrderedDict, Any

from puma.state_graph.puma_driver import PumaClickException
from puma.state_graph.state import State
from puma.state_graph.state_graph import StateGraph
from puma.state_graph.utils import filter_arguments


class RetryPolicy(str, Enum):
    """Controls whether a decorated action may be re-executed after a PumaClickException."""

    NEVER = 'never'
    VERIFY_FIRST = 'verify_first'
    ALWAYS = 'always'


class UncertainActionOutcomeError(PumaClickException):
    """Raised when an action fails after execution began and cannot safely be retried."""

    def __init__(
        self,
        message: str,
        *,
        action_name: str,
        outcome: str = 'uncertain',
        original_exception: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.action_name = action_name
        self.outcome = outcome
        self.original_exception = original_exception


def _assert_verify_with_function_is_valid(verify_with: type[Any]):
    """
    Validate that the 'verify_with' passed to the action is valid, else throw an error.

    :param verify_with: the object passed as 'verify_with'
    :raises TypeError: if the verification function is not a callable
    """
    if not isinstance(verify_with, Callable):
        raise TypeError(f"'verify_with' must be a callable, instead is: {type(verify_with)}")


def _execute_post_action_verification(puma_ui_graph: StateGraph, action: Callable, verify_with: Callable, arguments: OrderedDict[str, Any]):
    """
    Run the given post action verification function and log the results. Returns to the current state
    of the graph at the end of the verification execution.

    :param puma_ui_graph: the application state graph, in the state after the execution of the action
    :param action: function executed as action
    :param verify_with: the post action verification function
    :param arguments: the bound arguments of the action which will be passed to the verification
    """
    gtl_logger = puma_ui_graph.gtl_logger
    # store current state, so we can return to it at the end
    state_before_verify_with = puma_ui_graph.current_state

    # run the post action if present, catching any domain exceptions,
    # since these should not interrupt the rest of the actions
    bound_args = filter_arguments(verify_with, app=puma_ui_graph, **arguments)
    try:
        success = verify_with(**bound_args.arguments)
    except PumaClickException as e:
        gtl_logger.warn(f"Verifying with '{verify_with.__name__}' failed due to exception: {str(e)}")
    else:
        # enforce type here, since we have no typed API call to enforce it with
        if not isinstance(success, bool):
            raise ValueError(f"result of 'verify_with' should be a bool, instead is: {type(success)}, with value: {success}")

        gtl_logger.info(f"Action '{action.__name__}' {'succeeded' if success else 'failed'}")

    # always return to our original state, even if verification failed
    puma_ui_graph.go_to_state(state_before_verify_with, **arguments)


def _check_pre_retry_verification(
    puma_ui_graph: StateGraph,
    func: Callable,
    verify_with: Callable,
    arguments: OrderedDict[str, Any],
    original_exception: Exception,
) -> None:
    """
    Verify whether an action's intended side effect has already occurred before retrying.

    Return only if verification reports the side effect did not occur. Raise
    UncertainActionOutcomeError if the effect is observed or verification fails.
    """
    gtl_logger = puma_ui_graph.gtl_logger
    state_before_verify = puma_ui_graph.current_state
    bound_args = filter_arguments(verify_with, app=puma_ui_graph, **arguments)
    try:
        already_completed = verify_with(**bound_args.arguments)
    except Exception as verify_err:
        gtl_logger.warning(
            f"Pre-retry verification '{verify_with.__name__}' for action '{func.__name__}' failed: {verify_err}"
        )
        raise UncertainActionOutcomeError(
            f"Action '{func.__name__}' failed and pre-retry verification raised {type(verify_err).__name__}: {verify_err}",
            action_name=func.__name__,
            outcome='verification_failed',
            original_exception=original_exception,
        ) from original_exception

    if not isinstance(already_completed, bool):
        raise ValueError(
            f"result of 'verify_with' should be a bool, instead is: {type(already_completed)}, with value: {already_completed}"
        )

    puma_ui_graph.go_to_state(state_before_verify, **arguments)

    if already_completed:
        gtl_logger.warning(
            f"Action '{func.__name__}' raised {type(original_exception).__name__}, but pre-retry verification "
            f"'{verify_with.__name__}' confirmed the effect already occurred; skipping retry."
        )
        raise UncertainActionOutcomeError(
            f"Action '{func.__name__}' failed after producing its side effect; retry skipped",
            action_name=func.__name__,
            outcome='observed_completed',
            original_exception=original_exception,
        ) from original_exception



def action(state: State, end_state: State = None, *, retry_policy: RetryPolicy | str = RetryPolicy.VERIFY_FIRST):
    """
    Decorator to wrap a function with logic to ensure a specific state before execution.

    This decorator ensures that the application is in the specified state before executing
    the wrapped function. It is useful for performing actions within an app, such as sending
    a message, while ensuring the correct state.

    If a PumaClickException occurs during the execution of the function, recovery and retry
    behaviour is governed by ``retry_policy``:
    - ``RetryPolicy.VERIFY_FIRST`` (default): recover the state, then only retry once if
      ``verify_with`` is provided and returns ``False``. Otherwise raise ``UncertainActionOutcomeError``.
    - ``RetryPolicy.NEVER``: never retry after the action body has started; raise ``UncertainActionOutcomeError``.
    - ``RetryPolicy.ALWAYS``: recover the state and retry once on ``PumaClickException`` (still
      respecting ``verify_with`` if provided).

    Non-``PumaClickException`` errors (including ``KeyboardInterrupt``, ``SystemExit``, and
    cancellation/generic exceptions) are never retried.

    :param state: The target state to ensure before executing the decorated function.
    :param end_state: Defines if this action ends in a different state (Optional)
    :param retry_policy: Retry policy on PumaClickException (default: RetryPolicy.VERIFY_FIRST)
    :return: A decorator function that wraps the provided function with state assurance logic.
    """
    policy = RetryPolicy(retry_policy)

    def decorator(func):
        def wrapper(*args, **kwargs):
            """
            Wrapper function that ensures the correct state and handles exception recovery.

            :param args: Positional arguments to pass to the decorated function.
            :param kwargs: Keyword arguments to pass to the decorated function.
            :return: The result of the decorated function.
            """
            verify_with = None
            if 'verify_with' in kwargs.keys():
                verify_with = kwargs.pop('verify_with')
                _assert_verify_with_function_is_valid(verify_with)

            # check that our decorated function has no parameter verify_with, else it would be passed automatically
            action_signature = inspect.signature(func)
            if 'verify_with' in action_signature.parameters:
                raise ValueError(f"the action '{func.__name__}' can't contain a parameter named 'verify_with'")

            bound_args = action_signature.bind(*args, **kwargs)
            bound_args.apply_defaults()
            arguments = bound_args.arguments
            arguments.pop('self')
            puma_ui_graph = args[0]
            # get the ground truth logger to log these actions
            gtl_logger = puma_ui_graph.gtl_logger
            try:
                puma_ui_graph.try_restart = True
                puma_ui_graph.go_to_state(state, **arguments)
                try:
                    gtl_logger.info(
                        f"Executing action '{func.__name__}' with arguments: {args[1:]} and keyword arguments: {kwargs} for application: {puma_ui_graph.__class__.__name__}")
                    result = func(*args, **kwargs)
                except UncertainActionOutcomeError:
                    raise
                except PumaClickException as e:
                    gtl_logger.info(f"Failed to execute action '{func.__name__}': {type(e).__name__}: {e}")
                    if policy == RetryPolicy.NEVER:
                        raise UncertainActionOutcomeError(
                            f"Action '{func.__name__}' failed with retry_policy='never'",
                            action_name=func.__name__,
                            outcome='retry_disabled',
                            original_exception=e,
                        ) from e
                    if policy == RetryPolicy.VERIFY_FIRST and verify_with is None:
                        gtl_logger.warning(
                            f"Action '{func.__name__}' failed with no pre-retry 'verify_with' predicate; "
                            f"skipping retry to avoid duplicating side effects."
                        )
                        raise UncertainActionOutcomeError(
                            f"Action '{func.__name__}' failed with uncertain outcome; retry skipped",
                            action_name=func.__name__,
                            outcome='uncertain',
                            original_exception=e,
                        ) from e

                    try:
                        puma_ui_graph.recover_state(state)
                        puma_ui_graph.go_to_state(state, **arguments)

                        if verify_with is not None:
                            _check_pre_retry_verification(puma_ui_graph, func, verify_with, arguments, e)

                        gtl_logger.info(f"Retrying action '{func.__name__}'")
                        result = func(*args, **kwargs)
                    except UncertainActionOutcomeError:
                        raise
                    except PumaClickException as retry_error:
                        raise UncertainActionOutcomeError(
                            f"Action '{func.__name__}' could not recover or complete its retry",
                            action_name=func.__name__,
                            original_exception=e,
                        ) from retry_error

                gtl_logger.info(
                        f"Executed action '{func.__name__}' with arguments: {args[1:]} and keyword arguments: {kwargs} for application: {puma_ui_graph.__class__.__name__}")

                if verify_with is not None:
                    gtl_logger.info(f"Verifying action with '{verify_with.__name__}' using arguments: {args[1:]} and keyword arguments: {kwargs} for application: {puma_ui_graph.__class__.__name__}")
                    _execute_post_action_verification(puma_ui_graph, func, verify_with, arguments)

                puma_ui_graph.try_restart = True

                if end_state:
                    puma_ui_graph.current_state = end_state
                return result
            except Exception:
                gtl_logger.exception("Unexpected exception while executing an action")
                raise

        # used by the StateGraph metaclass to validate that the action accepts the contextual arguments of its state
        wrapper.action_state = state
        wrapper.action_function = func
        wrapper.retry_policy = policy

        return wrapper

    return decorator
