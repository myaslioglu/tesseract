"""The watching cell: a user-level observer that reports what is new on one Mac and changes nothing."""

RETAIN_DAYS = 30
WINDOW = 86_400
BASELINE_DAYS = 3
INTERVALS = {"executions": 2, "connections": 15, "startup": 60, "self": 300, "signins": 600}
BUDGET = 0.02
