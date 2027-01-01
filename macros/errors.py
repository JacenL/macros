"""What can stop a step of any macro (see runner.BaseBot for what happens then)."""


class NeedRecovery(Exception):
    """The game is not in the state expected: get back to a known one."""


class ScreenBlocked(Exception):
    """A system dialog covers the game: the user's to answer."""
