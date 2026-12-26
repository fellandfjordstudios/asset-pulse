#!/usr/bin/env python3
"""THE RENDERS' ORDER, A NEW START EACH RUN.

    tools/render_order.py <run number> <card.json>...     the cards, one a line

The renders stop at a budget (PULSE_RENDER_BUDGET_S) and the rest are put off to
the next run. Begun at the alphabet's first each time, the next run put off the
same ones: when the library's render or bake code moves, every subject's key
moves with it, the store serves nothing, and the run starts over at `alga`. On
2026-12-25 nothing after built/plank-footbridge, the 96th of 229, was drawn.

So each run starts further on, by the golden section of the list, and goes
round. Runs that each draw 39 in 100 draw every subject in any three in a row,
and runs that draw 25 in 100 in any five, with nothing kept between them. What a
run does not reach keeps its live picture (tools/catalog_guard.py).
"""
import sys

GOLDEN = (5 ** 0.5 - 1) / 2


def order(number, cards):
    cards = sorted(cards)
    start = int(number * GOLDEN % 1 * len(cards))
    return cards[start:] + cards[:start]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print("\n".join(order(int(sys.argv[1]), sys.argv[2:])))
