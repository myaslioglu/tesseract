"""Errors the CLI turns into exit codes: a usage error is 2, an owner needed without a terminal is 22."""


class UsageError(Exception):
    """The command cannot run as given; nothing was changed."""


class OwnerNeeded(Exception):
    """The command needs the owner at a terminal."""
