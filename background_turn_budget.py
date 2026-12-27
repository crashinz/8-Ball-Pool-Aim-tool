"""Bounded background retry search; reserve input time on the original turn."""

def search_budget(clock,now,*,retry=False,maximum=10.):
    if not retry:return clock.search_budget(now,maximum=maximum)
    # Recovery goes directly to the shared contact search (budget <=2). It
    # may use the final four planning seconds, never another full search.
    # Ten seconds remain before the 30-second game timer for measured input.
    elapsed=0. if clock.started is None else max(0.,now-clock.started)
    return max(0.,min(2.,20.-elapsed))


def online_search_budget(clock,now,*,retry=False):
    """Allow more comparison time only inside the existing preparation window."""
    return search_budget(clock,now,retry=retry,maximum=14.)
