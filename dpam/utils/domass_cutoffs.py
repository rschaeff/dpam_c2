"""
DOMASS probability cutoffs.

The cutoffs belong with the DOMASS checkpoint they were calibrated for, so they are read
from an optional file next to it, ``{data_dir}/domass_cutoffs``. Without the file the v1
values apply, which were chosen for the production checkpoint ``domass_epo29``.

File format: one ``name value`` pair per line; ``#`` starts a comment. Unknown names are
an error, so a typo cannot silently fall back to a default.

    # cutoffs for this checkpoint
    min_prob        0.6     # step 17: candidates below this are not confident
    tgroup_window   0.05    # step 17: T-groups within this of the best are "similar"
    full_prob       0.85    # step 23: minimum probability for a full or part hit
"""

from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Optional

CUTOFFS_FILENAME = 'domass_cutoffs'


@dataclass(frozen=True)
class DomassCutoffs:
    min_prob: float = 0.6
    tgroup_window: float = 0.05
    full_prob: float = 0.85

    def __post_init__(self):
        for f in fields(self):
            v = getattr(self, f.name)
            if not 0.0 <= v <= 1.0:
                raise ValueError(f'DOMASS cutoff {f.name}={v} is outside [0, 1]')


def load_domass_cutoffs(data_dir: Optional[Path] = None, **overrides) -> DomassCutoffs:
    """
    Cutoffs for the checkpoint in data_dir: v1 defaults, then ``{data_dir}/domass_cutoffs``
    if it exists, then any keyword overrides that are not None.
    """
    cutoffs = DomassCutoffs()
    names = {f.name for f in fields(DomassCutoffs)}

    if data_dir is not None:
        path = Path(data_dir) / CUTOFFS_FILENAME
        if path.exists():
            values = {}
            with open(path) as fp:
                for n, line in enumerate(fp, 1):
                    words = line.split('#', 1)[0].split()
                    if not words:
                        continue
                    if len(words) != 2 or words[0] not in names:
                        raise ValueError(f'{path}:{n}: expected "<name> <value>" with name in '
                                         f'{sorted(names)}, got {line.strip()!r}')
                    try:
                        values[words[0]] = float(words[1])
                    except ValueError:
                        raise ValueError(f'{path}:{n}: {words[1]!r} is not a number') from None
            cutoffs = replace(cutoffs, **values)

    unknown = set(overrides) - names
    if unknown:
        raise TypeError(f'unknown DOMASS cutoff(s): {sorted(unknown)}')
    given = {k: v for k, v in overrides.items() if v is not None}
    return replace(cutoffs, **given) if given else cutoffs
