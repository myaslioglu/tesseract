"""Errors the CLI turns into exit codes: a usage error is 2, an owner needed without a terminal is 22, an
unhealthy gate is 23."""


class UsageError(Exception):
    """The command cannot run as given; nothing was changed."""


class OwnerNeeded(Exception):
    """The command needs the owner at a terminal."""


class Unhealthy(Exception):
    """The gate failed its self-check: it refuses to act; only status, log verify and attest work (spec §11)."""
