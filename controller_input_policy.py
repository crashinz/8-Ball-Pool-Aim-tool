"""Shared native/background policy for a new check of held input.

Input adapters report measurements. They cannot reuse a prior approval when
those measurements change; both controllers use this policy before simulation.
"""
from input_quantization import small_readback_change


def can_recheck(plan,before,after,attempts,elapsed):
    from practice_runner import same_shot,same_input_view,input_matches
    return (0<=elapsed<=1.5 and type(attempts) is int and 0<=attempts<2
        and same_shot(before,after) and same_input_view(before,after)
        and input_matches(plan,after)
        and small_readback_change(before['controls'],after['controls']))
