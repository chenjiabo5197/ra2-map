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


def team_waypoint(index):
    # Team creation currently uses single-letter waypoints in both the team and the action.
    if not 0 <= index < 26:
        raise ValueError(f'team waypoint must be in 0..25: {index}')
    return chr(65+index)


def act(n,arg=0,kind=0,wp='A'):
    return f'{n},{kind},{arg},0,0,0,0,{wp}'


class TriggerWriter:
    """Write only allocated triggers and validate references before serialization."""

    def trigger(self,num, name, tests, actions, repeat=False, owner=None, disabled=False,
                difficulties='1,1,1'):
        if owner is None:
            owner = self.player
        self.ids.check(num)
        key,tag = f'0100{num:04d}',f'0200{num:04d}'
        if key in self.triggers:
            raise ValueError(f'trigger {key} already written, cannot reuse for {name!r}')
        self.triggers[key] = f'{owner},<none>,{name},{int(disabled)},{difficulties},0'
        self.tags[tag] = f'{2 if repeat else 0},{name} 1,{key}'
        self.events[key] = ','.join([str(len(tests)),*(f'{e},0,{v}' for e,v in tests)])
        self.actions[key] = ','.join([str(len(actions)),*actions])

    def check_sections(self):
        """Fail before writing if trigger ids or their references are inconsistent."""
        if not (set(self.triggers) == set(self.events) == set(self.actions) ==
                {row.split(',')[2] for row in self.tags.values()}):
            raise ValueError('unmatched trigger/tag/event/action keys')
        for key, row in self.actions.items():
            parts = row.split(',')
            count, items = int(parts[0]), parts[1:]
            if len(items) != count * 8:
                raise ValueError(f'bad action count in {key}')
            for i in range(0, len(items), 8):
                op, arg = items[i], items[i+2]
                if op in ('53', '54') and arg not in self.triggers:
                    raise ValueError(f'action in {key} references missing trigger {arg}')
