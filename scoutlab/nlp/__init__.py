"""Arabic NLP for the scoutlab report: normalisation, auditable grammar rules, and a
trained defect detector that runs before any sentence ships.

The split is deliberate.  Rules cover what Arabic grammar states exactly (numeral
agreement, doubled words, unbalanced parentheses).  The trained model covers the
rest: it learned from the real sentences this generator produces, and its numbers
are measured on sentences it never saw.
"""
from . import ar, rules  # noqa: F401
