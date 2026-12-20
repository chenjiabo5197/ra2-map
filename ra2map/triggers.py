"""Deterministic trigger id allocation with collision detection.

RA2 mission sections use a handful of independent numeric namespaces:
Triggers/Tags/Events/Actions share one trigger id, TeamTypes/TaskForces/
ScriptTypes share a team counter, and AITriggerTypes has its own.  Allocate
trigger ids through TriggerIds before writing sections so adding waves or
production orders cannot silently overwrite an existing trigger.
"""


class TriggerIds:
    MAX_ID = 9999

    def __init__(self):
        self.used = {}

    def claim(self, num, name):
        if not 0 <= num <= self.MAX_ID:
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
        if start < 0 or start + count > self.MAX_ID + 1:
            raise ValueError(f'trigger block out of range: {start} + {count} ({name})')
        # Find the whole run before reserving anything. A failed request leaves
        # the remaining ids available to the caller.
        first = start
        for num in range(start, self.MAX_ID + 1):
            if num in self.used:
                first = num + 1
            elif num - first + 1 == count:
                for n in range(first, num + 1):
                    self.claim(n, name)
                return first
        raise ValueError(f'no block of {count} free trigger ids from {start} ({name})')

    def check(self, num):
        """Assert that a trigger id was allocated before it is written."""
        if num not in self.used:
            raise ValueError(f'trigger id {num} was not allocated')
        return num
