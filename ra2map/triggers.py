"""Deterministic trigger id allocation with collision detection.

RA2 mission sections use a handful of independent numeric namespaces:
Triggers/Tags/Events/Actions share one trigger id, TeamTypes/TaskForces/
ScriptTypes share a team counter, and AITriggerTypes has its own.  Allocate
trigger ids through TriggerIds before writing sections so adding waves or
production orders cannot silently overwrite an existing trigger.
"""


class TriggerIds:
    def __init__(self):
        self.used = {}

    def claim(self, num, name):
        if not 0 <= num <= 9999:
            raise ValueError(f'trigger id out of range: {num} ({name})')
        if num in self.used:
            raise ValueError(
                f'trigger id {num} already claimed by {self.used[num]!r}, '
                f'cannot use for {name!r}')
        self.used[num] = name
        return num

    def claim_block(self, count, name, start=0):
        """Reserve the first free contiguous block of `count` ids at or after `start`."""
        if count < 1:
            raise ValueError('trigger block size must be positive')
        num = start
        while True:
            block = range(num, num + count)
            if all(n not in self.used for n in block):
                for n in block:
                    self.claim(n, name)
                return num
            num += 1

    def check(self, num):
        """Assert that a trigger id was allocated before it is written."""
        if num not in self.used:
            raise ValueError(f'trigger id {num} was not allocated')
        return num
