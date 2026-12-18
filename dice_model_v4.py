from itertools import product
import matplotlib.pyplot as plt


# ===== REQUIREMENTS =====
# A requirement is a small function: give it a die, it says True or False.
# Equipment uses these to decide which dice it is allowed to take.

def any_die(die):
    return True

def even(die):
    return die % 2 == 0

def odd(die):
    return die % 2 == 1

def at_least(n):
    return lambda die: die >= n

def at_most(n):
    return lambda die: die <= n

def exactly(n):
    return lambda die: die == n


# ===== EFFECTS =====
# An EFFECT is one result that regular equipment can produce when it is used.
#   name:   what it produces ("damage", "shield", "burn", ...)
#   amount: how much. Either a function of the die ("lambda die: die + 2"),
#           or a plain number for a flat amount ("3" means always 3).
#   when:   which dice trigger it (default: any die, so it always happens)

DOUBLE_NEXT = "double next"     # a special effect name: the engine handles it itself

def effect(name, amount=lambda die: die, when=any_die):
    if not callable(amount):                # a plain number: always the same amount
        flat = amount
        amount = lambda die: flat
    return {"name": name, "amount": amount, "when": when}


# ===== EQUIPMENT: TWO KINDS =====
# Both kinds take dice in list order, and both can be marked use_first.
#   requires:  which dice it is allowed to take
#   prefer:    of the dice it is allowed to take, does it want the "highest" or "lowest"?
#   use_first: True means it is used before the other equipment (dice are still
#              handed out in list order).

# REGULAR equipment takes up to `uses` dice. Each die is one use, and each use
# produces the piece's effects right away.
def equipment(effects, requires=any_die, uses=1, prefer="highest", use_first=False):
    return {"kind": "regular", "effects": effects, "requires": requires,
            "uses": uses, "prefer": prefer, "use_first": use_first}


# COUNTDOWN equipment counts down from `start`. Every die it takes counts the number
# down. At 0 it is used once (anything left over is wasted), takes no more dice, and
# starts over next turn. It never looks at the dice it took, so what it gives is flat:
#   gives: {"effect name": amount}
def countdown_equipment(start, gives, requires=any_die, prefer="highest", use_first=False):
    return {"kind": "countdown", "start": start, "gives": gives, "requires": requires,
            "prefer": prefer, "use_first": use_first}


# The equipment library: define each piece ONCE here, then enemies can share it.
EQUIPMENT = {
    "Broadsword": equipment(prefer="highest", effects=[
        effect("damage", amount=lambda die: die + 2),
    ]),
    "Small Shield": equipment(requires=at_most(3), prefer="highest", effects=[
        effect("shield"),
    ]),
    "Robo Fist": equipment(requires=at_least(3), uses=3, prefer="highest", effects=[
        effect("damage", amount=3),
    ]),
    "Fireball": equipment(requires=even, prefer="highest", effects=[
        effect("damage"),
        effect("burn", amount=1),
    ]),
    "Shovel": equipment(prefer="highest", effects=[
        effect("damage"),
        effect("weaken", amount=1, when=exactly(6)),
    ]),
    "Puppy Bite": equipment(requires=even, prefer="lowest", effects=[
        effect("damage", amount=4),
    ]),
    "Woof Woof Woof": countdown_equipment(start=8, use_first=True, gives={DOUBLE_NEXT: 1}),
    "Marine Gun": countdown_equipment(start=20, gives={"damage": 10}),
    "Slime Ball": equipment(requires=even, prefer="highest", effects=[
        effect("poison", amount=2),
    ]),
    "Magic Missile": equipment(requires=even, prefer="highest", effects=[
        effect("damage", amount=5),
    ]),
    "Magic Shield": equipment(requires=odd, prefer="highest", effects=[
        effect("shield", amount=3),
    ]),
    "Rosewood Spear": equipment(prefer="highest", effects=[
        effect("damage"),
        effect("thorns", amount=2),
    ]),
}


# ===== ENEMIES =====
# Each enemy: (its equipment in priority order, how many d6 it rolls)
# Dice are handed out in list order: the first piece takes the dice it wants first.

ENEMIES = {
    "Frog": (
        [
            EQUIPMENT["Broadsword"],
            EQUIPMENT["Small Shield"],
        ],
        2,
    ),
    "Robobot": (
        [
            EQUIPMENT["Robo Fist"],
        ],
        3,
    ),
    "Wolf Puppy": (
        [
            EQUIPMENT["Puppy Bite"],
            EQUIPMENT["Woof Woof Woof"],
        ],
        3,
    ),
    "Space Marine": (
        [
            EQUIPMENT["Marine Gun"],
        ],
        3,
    ),
    "Slime": (
        [
            EQUIPMENT["Slime Ball"],
            EQUIPMENT["Slime Ball"],        # the same piece twice: it carries two
        ],
        2,
    ),
    "Magician": (
        [
            EQUIPMENT["Magic Missile"],
            EQUIPMENT["Magic Shield"],
        ],
        1,
    ),
    "Gardener": (
        [
            EQUIPMENT["Shovel"],
        ],
        2,
    ),
    "Hothead": (
        [
            EQUIPMENT["Fireball"],
        ],
        2,
    ),
    "Rose": (
        [
            EQUIPMENT["Rosewood Spear"],
        ],
        2,
    ),
}


# ===== PLAYING ONE TURN =====
# The engine carries a STATE from turn to turn:
#   (doubles waiting, (counter for each countdown piece, in list order))

def starting_state(loadout):
    counters = tuple(piece["start"] for piece in loadout if piece["kind"] == "countdown")
    return (0, counters)


def pick_die(piece, dice):
    """The die this piece wants out of the dice that are left, or None if it can't use any."""
    candidates = [d for d in dice if piece["requires"](d)]
    if not candidates:
        return None
    if piece["prefer"] == "highest":
        return max(candidates)
    return min(candidates)


def add_result(totals, name, amount):
    """Record one result in the totals. Returns how many doubles it made."""
    if name == DOUBLE_NEXT:
        return amount
    if amount:                                  # leave out anything that came to zero
        totals[name] = totals.get(name, 0) + amount
    return 0


# --- handing out the dice ---
def take_dice_regular(piece, dice):
    """Take up to `uses` dice out of the pool. Returns the dice taken."""
    taken = []
    for _ in range(piece["uses"]):
        die = pick_die(piece, dice)
        if die is None:
            break
        dice.remove(die)
        taken.append(die)
    return taken


def take_dice_countdown(piece, dice, remaining):
    """Take dice until the counter reaches 0. Returns the counter afterwards."""
    while remaining > 0:
        die = pick_die(piece, dice)
        if die is None:
            break
        dice.remove(die)
        remaining -= die
    return remaining


# --- using the equipment ---
def use_regular(piece, taken, boost, totals):
    """Use a regular piece once per die it took. Only the first use is doubled."""
    made = 0                                    # doubles this piece creates
    for number, die in enumerate(taken):
        repeats = 1 + boost if number == 0 else 1
        for _ in range(repeats):
            for fx in piece["effects"]:
                if fx["when"](die):             # only the effects this die triggers
                    made += add_result(totals, fx["name"], fx["amount"](die))
    return made


def use_countdown(piece, boost, totals):
    """Use a countdown piece once. Waiting doubles repeat it."""
    made = 0
    for _ in range(1 + boost):
        for name, amount in piece["gives"].items():
            made += add_result(totals, name, amount)
    return made


def play_turn(roll, loadout, state):
    """Play one turn. Returns (totals, new_state)."""
    waiting, counters = state
    dice = list(roll)

    # PASS 1: hand out the dice, in list order.
    records = []                                # (piece, dice it took, was it used?)
    new_counters = []
    counter_number = 0
    for piece in loadout:
        if piece["kind"] == "regular":
            taken = take_dice_regular(piece, dice)
            used = len(taken) > 0
        else:
            remaining = take_dice_countdown(piece, dice, counters[counter_number])
            taken = None                        # a countdown never looks at its dice
            used = remaining <= 0               # it reached 0, so it is used
            new_counters.append(piece["start"] if used else remaining)
            counter_number += 1
        records.append((piece, taken, used))

    # PASS 2: use the equipment, "use first" pieces going before the rest.
    totals = {}
    for piece, taken, used in sorted(records, key=lambda r: not r[0]["use_first"]):
        if not used:
            continue
        boost, waiting = waiting, 0             # waiting doubles apply to this piece
        if piece["kind"] == "regular":
            waiting = use_regular(piece, taken, boost, totals)
        else:
            waiting = use_countdown(piece, boost, totals)
    return totals, (waiting, tuple(new_counters))


# ===== THE FIRST TURN, ROLL BY ROLL =====
def enumerate_outcomes(num_dice, loadout):
    """Every possible roll for the first turn, with what it produces."""
    start = starting_state(loadout)
    outcomes = []
    for roll in product(range(1, 7), repeat=num_dice):
        totals, _ = play_turn(roll, loadout, start)
        outcomes.append((roll, totals))
    return outcomes


# ===== ODDS OVER MANY TURNS =====
MAX_WAITING = 12        # doubles waiting can in principle pile up forever; we stop counting here


def effect_names(loadout):
    """Every kind of result this loadout can make, not counting the doubling."""
    names = []
    for piece in loadout:
        if piece["kind"] == "regular":
            made = [fx["name"] for fx in piece["effects"]]
        else:
            made = list(piece["gives"])
        for name in made:
            if name != DOUBLE_NEXT and name not in names:
                names.append(name)
    return names


def build_table(num_dice, loadout):
    """For every state an enemy can start a turn in: where it goes next, and what it makes."""
    rolls = list(product(range(1, 7), repeat=num_dice))
    chance = 1 / len(rolls)
    names = effect_names(loadout)
    start = starting_state(loadout)

    table = {}
    to_visit = [start]
    while to_visit:
        state = to_visit.pop()
        if state in table:
            continue
        moves = {}                                  # {next state: chance}
        amounts = {name: {} for name in names}      # {effect: {amount: chance}}
        for roll in rolls:
            totals, new_state = play_turn(roll, loadout, state)
            if new_state[0] > MAX_WAITING:
                new_state = (MAX_WAITING, new_state[1])
            moves[new_state] = moves.get(new_state, 0) + chance
            for name in names:
                amount = totals.get(name, 0)
                amounts[name][amount] = amounts[name].get(amount, 0) + chance
        table[state] = {"moves": moves, "amounts": amounts}
        to_visit.extend(moves)
    return table, start


def long_run_chances(table, start):
    """How often the enemy starts a turn in each state, over a long fight."""
    chances = {state: 0.0 for state in table}
    chances[start] = 1.0
    for _ in range(100_000):
        new = {state: 0.0 for state in table}
        for state, chance in chances.items():
            for next_state, move_chance in table[state]["moves"].items():
                new[next_state] += chance * move_chance
        change = max(abs(new[s] - chances[s]) for s in table)
        chances = new
        if change < 1e-13:
            return chances
    raise RuntimeError("The long-run odds never settled down")


def long_run_odds(name):
    """For each effect: {amount: chance} on a typical turn in a long fight."""
    loadout, num_dice = ENEMIES[name]
    table, start = build_table(num_dice, loadout)
    chances = long_run_chances(table, start)

    names = effect_names(loadout)
    odds = {kind: {} for kind in EFFECT_COLORS if kind in names}
    for state, state_chance in chances.items():
        for kind, dist in table[state]["amounts"].items():
            if kind not in odds:
                continue
            for amount, amount_chance in dist.items():
                odds[kind][amount] = odds[kind].get(amount, 0) + state_chance * amount_chance
    return {kind: dict(sorted(dist.items())) for kind, dist in odds.items()}


# ===== CHARTS =====
# The color for each kind of effect. Add a line here for every new effect.
EFFECT_COLORS = {"damage": "red", "shield": "orange", "burn": "purple", "weaken": "green",
                 "poison": "olive", "thorns": "brown"}


def plot_rolls(name):
    """One stacked bar for every possible roll of the named enemy's first turn."""
    loadout, num_dice = ENEMIES[name]
    outcomes = enumerate_outcomes(num_dice, loadout)

    positions = list(range(len(outcomes)))      # 0, 1, 2, ... one spot per roll
    labels = [",".join(str(d) for d in roll) for roll, totals in outcomes]

    fig, ax = plt.subplots(figsize=(14, 5))

    bottoms = [0] * len(outcomes)               # where the next layer starts, per bar
    for kind, color in EFFECT_COLORS.items():
        heights = [totals.get(kind, 0) for roll, totals in outcomes]
        if not any(heights):                    # this enemy never makes this effect
            continue
        ax.bar(positions, heights, bottom=bottoms, color=color, label=kind.capitalize())
        bottoms = [b + h for b, h in zip(bottoms, heights)]

    ax.set_xticks(positions)
    ax.set_xticklabels(labels, rotation=90, fontsize=8)
    ax.set_xlabel("Roll")
    ax.set_ylabel("Total")
    ax.set_title(f"{name}: every possible first-turn roll")
    ax.legend()
    fig.tight_layout()
    return fig


def plot_odds(name):
    """One small chart per effect: how likely is each amount on a typical turn?"""
    distributions = long_run_odds(name)

    fig, axes = plt.subplots(1, len(distributions), sharey=True, squeeze=False,
                             figsize=(5 * len(distributions), 4))
    for ax, (kind, dist) in zip(axes[0], distributions.items()):
        shown = {amount: chance for amount, chance in dist.items() if chance >= 0.001}
        amounts = list(shown.keys())                  # amounts under 0.1% are left off the chart
        chances = list(shown.values())
        positions = list(range(len(amounts)))

        bars = ax.bar(positions, chances, color=EFFECT_COLORS[kind])
        ax.bar_label(bars, labels=[f"{c:.0%}" for c in chances], fontsize=8)
        ax.set_xticks(positions)
        ax.set_xticklabels(amounts)
        ax.set_ylim(0, max(chances) * 1.15)           # leave room for the labels on top

        average = sum(amount * chance for amount, chance in dist.items())
        ax.set_title(f"{kind.capitalize()} (average {average:.1f})")
        ax.set_xlabel("Amount")
    axes[0][0].set_ylabel("Chance")
    fig.suptitle(f"{name}: odds on a typical turn")
    fig.tight_layout()
    return fig


# ===== TRY IT =====
if __name__ == "__main__":
    for name in ENEMIES:
        print(name)
        for kind, dist in long_run_odds(name).items():
            average = sum(amount * chance for amount, chance in dist.items())
            print(f"   average {kind} per turn: {average:.2f}")
        plot_odds(name).savefig(f"{name.lower().replace(' ', '_')}_odds.png", dpi=120)
    plt.show()
