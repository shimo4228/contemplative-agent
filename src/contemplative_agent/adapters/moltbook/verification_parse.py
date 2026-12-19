"""Deterministic parser for Moltbook's obfuscated arithmetic CAPTCHA.

Rewritten 2026-07-07 (ADR-0062, 6th amendment) from the 601-challenge audit
corpus (docs/evidence/adr-0062-parser-rewrite/). The previous grammar grew by
per-failure patching; this version derives its rules from the corpus-observed
obfuscation layers instead:

- letter doubling (``ttwweennttyy``) — collapsed before lexicon lookup;
- word splitting (``tw en ty th ree``) — whole-atom merges, bounded
  primarily by the longest lexicon word rather than by a fragment-count
  window; a 12-atom cap (``_MAX_MERGE_ATOMS``) remains only as a scan-cost
  bound on adversarial many-atom input;
- leet substitution (``f0rce``) — ``0`` maps to ``o`` before scanning;
- homophone misspelling (``fife``, ``twenny``, ``thrirty``) — bounded fuzzy
  matching (edit distance 1 after collapse, minimum lengths, unique result);
  a misspelled number word that stayed invisible made the old parser submit
  a confidently wrong answer, the only deterministic-path wrongs in the
  corpus;
- duplicated number words (``fourteen fourteen``) — adjacent equal values
  collapse to one;
- multi-step phrasing (``gains eight ... increases by seven``) — operands
  and operations must interleave strictly (num op num [op num ...]) and are
  left-folded;
- implicit operations in the question tail (``... what is the total
  force?`` / ``... what is the product?`` / ``twelve newtons less``) —
  resolved only under the connective/unit/adjacency guards below.

Round 7 (2026-07-09, ADR-0062 7th amendment) extends the grammar from the
post-rewrite failure round of the live corpus:

- multiplicative markers (``by a factor of seven`` / ``doubled by two`` /
  ``each detects two``) — a marker word makes the surrounding pair a
  product, and beats a generic change-verb (``increases``/``accelerates``)
  in the same gap; a NON-adjacent trailing marker is scene noise and is
  ignored;
- adjacent ``times`` tail after a change-verb gap (``increases it by three
  times``) — corpus-accepted twins show the server means multiply;
- count multipliers (``and three claws`` / ``has two claws``) — a claw
  count after the second operand multiplies the per-claw magnitude (every
  corpus-accepted example is a product, none an add);
- explicit arithmetic instructions (``what is the sum of these`` /
  ``please add them``) — waive the like-unit guard that otherwise blocks
  an implicit add across unlike units;
- contradiction abstains — ``slows`` against a trailing ``combined`` cue,
  and a bare possessed count (``it has two, whats total``) whose noun was
  mangled away, both abstain instead of guessing;
- number-word fuzzy vs the collapsed canonical spelling (``fowr teen`` ->
  ``fowrten`` -> fourteen) for merged tokens of >= 6 letters, mirroring
  what operation verbs already do.

Round 8 (2026-07-15, ADR-0062 8th amendment) extends the grammar from the
post-round-7 failure round (the five live code_parse wrongs, 2026-07-10..14):

- number-word near-miss poisoning (``thyree`` / ``qthreee``) — a 4-5 letter
  token one edit from a COLLAPSED number word sits below the collapsed-fuzzy
  floor and used to drop silently; it now poisons the whole parse (abstain)
  instead of leaving a confident wrong answer;
- decimal composition (``five point five``) — a ``point`` lexeme between an
  integer operand and an adjacent bare unit digit composes a decimal value;
  a ``point`` adjacent to an operand that cannot compose abstains, a distant
  one is scene noise;
- transposed multiplicative markers (``duoubbles`` -> ``duobles``) — marker
  words additionally match at one adjacent transposition, which plain
  distance-1 fuzzy cannot see;
- restatement collapse (``speed is twenty three`` after ``twenty three``) —
  equal-value consecutive operands with an event-free gap collapse to one,
  the operand-level extension of ``_dedup_numbers``; the mangled
  restatement verb ``speed is`` (merged: ``speedis``, one edit from
  ``speeds``) joins the fuzzy stopwords so it cannot fill the gap as an op.

Round 9 (2026-07-26, ADR-0062 11th amendment) closes the six live code_parse
wrongs that accumulated after round 8 (2026-07-15..25). Every one of them is
an abstain — no new reading was added, because for each shape two readings
are attested and the corpus cannot say which the server wants:

- additive cues are read as a set — the subtract-vs-cue contradiction guard
  matched the single word ``combined`` while ``_ADDITIVE_CUES`` has three
  members, so a ``total``-cued subtract chain walked past it;
- a chain of more than two operands broken by an ``and`` in one of its gaps
  abstains — a clause boundary means two statements glued, not one fold;
- a ``*`` between an operand and its own unit noun (the same noun that
  follows the other operand) is punctuation inside a quantity, not the
  operation between two quantities;
- a tens+unit compound with one half mangled away poisons the parse instead
  of answering on the surviving half — the round-8 near-miss doctrine one
  size down, positionally bound so the three-letter floor stays safe. Where
  the vanished half is beyond lexical reach entirely (``trween``), the guard
  matches the leftover shape rather than confirming a tens word.

Round 10 (2026-12-19, ADR-0062 fourteenth amendment) works through the wrongs
of 2026-07-26..12-19 and the challenges the platform reissues:

- words the obfuscator cut in the wrong place — tens+unit compounds with no
  boundary between the halves (``twen tythree``), one adjacent transposition
  (``trheee``, ``thrity``), and scene words whose fragments look like numbers
  or operators (``an te nna``, ``f ight``, ``per hour``, ``cen times``);
- symbols that are punctuation — inside a word (``cla*w``) or after a word
  that introduces a noun (``the other* claw``);
- number words that measure nothing — ``with one claw``, ``these two``, and a
  quantity the sentence takes back (``twenty? noo sorry seven``);
- products stated by a phrase — ``four lobsters push together``, ``strikes
  four``, ``two fold``, ``three kilograms accelerates at two``, ``force *
  distance``, and rate times time under ``how far``;
- ``grabs away N`` subtracts, whatever cue closes the question;
- further abstains — lost halves recognisable by their ending, a long chain
  that repeats an operand, and an additive chain under an impulse question.

It stays precision-first: a parsed answer is returned only when the whole
event stream fits the grammar; every ambiguity abstains (``None``) so the
LLM chain still runs. A wrong code parse is worse than ``None``.

Matching is whole-token equality (or distance-1 fuzzy) over merged whole
atoms, never substring matching: ``antenna`` never yields ``ten`` because it
never *equals* (nor is within one edit of) ``ten``.

The challenge text is untrusted. This parser never executes or interprets it
as instructions — it only matches obfuscated number words and arithmetic
cues, is length-bounded against a malicious oversized payload, and fails
closed to ``None``.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, DivisionByZero, InvalidOperation
from typing import Generic, NamedTuple, TypeVar

from .config import MAX_CHALLENGE_INPUT as _MAX_INPUT

# The parser receives the raw, untrusted challenge before the LLM path's
# length guard, so ``_MAX_INPUT`` bounds its own input: anything longer than a
# real CAPTCHA phrase is malicious or unparseable by the finite grammar —
# abstain. The bound is shared via config so the parser and LLM-path limits
# cannot drift.

_ADD = "+"
_SUB = "-"
_MUL = "*"
_DIV = "/"
# Internal variant of _ADD for generic change-verbs ("increases",
# "accelerates"): they mean add on their own (corpus-accepted many times
# over) but are OVERRIDDEN to multiply by an explicit multiplicative marker
# ("by a factor of seven") in the same gap or an adjacent "times" tail.
# Normalised back to _ADD before computing.
_ADD_CHANGE = "+change"


def _normalize_op(op: str) -> str:
    return _ADD if op == _ADD_CHANGE else op


_UNITS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
_TEENS = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

# Operation cues are matched on the verb in the challenge body. ``-``, ``/``
# and ``x`` are deliberately NOT taken as literal operators: they are
# pervasive obfuscation noise (``b-StErS``, ``HoW/``). Only literal ``+`` and
# ``*`` are treated as symbol cues, and only when positioned between operands
# (a stray trailing ``what is+ total force?`` is noise — see _resolve).
#
# Quantity-introducing verbs (``exerts``, ``applies``, ``pushes``, ``has``)
# are deliberately absent: they attach a magnitude to a subject, they do not
# combine two magnitudes ("one claw exerts X and the other exerts Y" is an
# implicit ADD resolved by the question tail, not by "exerts").
_OP_WORDS = {
    # add
    "plus": _ADD,
    "add": _ADD,
    "adds": _ADD,
    "added": _ADD,
    "gain": _ADD,
    "gains": _ADD,
    "gained": _ADD,
    "give": _ADD,
    "gives": _ADD,
    "more": _ADD,
    "increases": _ADD_CHANGE,
    "increased": _ADD_CHANGE,
    "accelerates": _ADD_CHANGE,
    "accelerate": _ADD_CHANGE,
    "acquires": _ADD,
    "acquire": _ADD,
    "speeds": _ADD_CHANGE,
    # subtract
    "minus": _SUB,
    "less": _SUB,
    "lose": _SUB,
    "loses": _SUB,
    "lost": _SUB,
    "fewer": _SUB,
    "drop": _SUB,
    "drops": _SUB,
    "slows": _SUB,
    "decreases": _SUB,
    "decreased": _SUB,
    "reduces": _SUB,
    "reduce": _SUB,
    "subtracts": _SUB,
    "subtract": _SUB,
    "reducing": _SUB,
    # multiply
    "times": _MUL,
    "multiplied": _MUL,
    "multiply": _MUL,
    "multiplies": _MUL,
    "multiplication": _MUL,
    "amplifies": _MUL,
    "duplicates": _MUL,
    "fold": _MUL,
    "folds": _MUL,
    "product": _MUL,
    # divide — the 601-challenge corpus contains ZERO division challenges;
    # only unambiguous explicit words are kept (for the grammar's symmetry),
    # while the prose-ambiguous "splits"/"split"/"shared" of the previous
    # lexicon are dropped: the corpus uses them as scene prose ("a claw
    # struggle splits on territory", "shares claw"), where reading them as
    # division turned a correct implicit add into 30/14.
    "divided": _DIV,
    "divide": _DIV,
    "divides": _DIV,
    "quotient": _DIV,
}

# Literal operator symbols that are signal (when between operands).
_SYMBOL_OPS = {"+": _ADD, "*": _MUL}

# Multiplicative marker words (round 7). A marker between two operands makes
# the pair a product — filling an empty gap ("the force is doubled by two")
# or beating a generic change-verb in the same gap ("increases velocity by a
# factor seven"; twin-confirmed: "times a molting growth factor is seven" =
# 161.00 accepted). A marker AFTER the last operand is scene noise
# ("...dominance fights lobster velocity um physicx factors" = 47.00
# accepted as a plain add) and is ignored in the explicit-chain path.
# "times" itself stays an _OP_WORDS entry: unlike these nouns it IS the
# operator when it sits between operands, and its adjacent-tail behaviour is
# handled by the change-verb override in _resolve.
_MUL_MARKER_WORDS = {
    "factor",
    "factors",
    "doubled",
    "doubles",
    "double",
    "each",
}

# Possession/usage verbs in the SAME-SUBJECT form "it has/uses" directly
# before a BARE second operand ("...and it has twoo, whats total force?"):
# corpus "has" is additive when another entity holds the quantity ("the
# weaker claw has fourteen" = add) but multiplicative when the same subject
# possesses a count of claws ("it has two claws" = 50.00 accepted for
# 25x2). With the count noun mangled away, the same-subject bare form is
# ambiguous — abstain. The "<noun> has N" form stays an implicit add.
_POSSESSION_VERBS = {"has", "uses"}
_SAME_SUBJECT_WORDS = {"it"}

# Imperative additive tail words ("please add them"): an explicit
# instruction, unlike question framing ("how many more?"), so it resolves
# the implicit add and waives the like-unit guard.
_IMPERATIVE_ADD_WORDS = {"add", "added"}

# Count-noun after the second operand that turns it into a multiplier
# ("three claws strike together" / "has two claws"): every corpus-accepted
# example is a product. Matched on the collapsed atom directly after the
# operand, or on two merged atoms (the obfuscator splits it into "cla ws").
_COUNT_NOUN = "claws"
_CLAW_NOUN = "claw"
# Endings of the corpus's unit nouns ("newtons", "nootons", "centimeters").
_UNIT_TAILS = ("tons", "ters")
_MASS_UNIT = "kilogram"
# Newton's second law as the corpus words it: "accelerates at two METERS PER
# second", with "what is the force" as the question. The preposition may be
# merged into the number ("at tw oo").
_ACCELERATION_RE = re.compile(r"acel[a-z]{2,8}$")
_LENGTH_UNIT_RE = re.compile(r"m+e*t+e*r")
_METERS_PER_RE = re.compile(r"m+e*t+e*r+s*per")
_REMOVAL_ADVERB = "away"
# Verbs that make "away" a removal ("grabs away twenty two"); "crawls away" is
# a direction.
_REMOVAL_VERBS = ("grab", "grabs", "take", "takes", "snatch", "snatches", "steal", "steals")
_FORCE_FACTORS = ("neuron", "distance", "time", "velocity", "velawcit")
# The question stands right after the duration; "for four seconds TWICE, how
# far" or "then ten meters more" changes the distance.
_DURATION_THEN_HOW_FAR_RE = re.compile(r"(second|minute|hour)s?\*?(u+m+|uhm|er)*\*?howfar")
# "... and RESTS for four seconds" is not swimming at the rate.
_PAUSE_STEMS = ("rest", "stop", "paus", "slow", "halt", "wait", "half")
_TIME_UNITS = ("second", "minute", "hour")
# Verbs whose bare number counts repetitions of the first quantity.
_STRIKE_VERBS = {"strike", "strikes"}
_REPEAT_VERB = "repeated"
# The striker must be the claw already named, right after the force: "newtons
# and it strikes three", "per strike and strikes seven", "when it strikes and
# during a dominance fight it strikes four". A striker named anew ("the right
# claw strikes twelve", "the rival behind it strikes") states its own force.
_SAME_STRIKER_RE = re.compile(
    r"n[a-z]{4,8}(((and|when|andwhen)it|perstrikeand)strikes?|whenitstrikes?[a-z]*fightitstrikes?)"
)
_NEW_STRIKER_STEMS = ("other", "claw", "lob")
# What such a number may be followed by: the question, or the thing struck.
_STRUCK_THING = "shel"
# Round 10: "... and four LOBSTERS push together, total force?" multiplies the
# same way (twins: 15 x 4, 23 x 2, 32 x 14 accepted).
_LOBSTERS = "lobsters"
# How the corpus introduces that count ("and four", "there are four", "each of
# seven", "for four"). A number after a verb ("fights five lobsters") is not one.
_BODY_COUNT_INTRODUCERS = ("and", "are", "but", "by", "for", "if", "of", "these", "with", "*")
_FOLD_WORDS = {"fold", "folds"}
# "one claw newton" is a quantity.
_CLAW_UNIT_RE = re.compile(r"c+l+a+w+n+[eo]+[uw]*t+o+n")
# "these two" names the operands already given only in a question about them;
# "and these two newtons" is a quantity.
_GIVEN_PAIR_RUN_UPS = ("ofthese", "isthese", "ifthese", "multiplythese")
_FILLER_ATOMS = {"um", "umh", "uhm", "uh", "er", "erm", "hm"}
# What lobsters multiply: a force ("newtons", "nootons", "neutwons", "neurons")
# or, once, a pace ("meters per minute and these four lobsters"), named right
# after the number.
_MEASURE_UNIT_RE = re.compile(r"n[eouw]{1,4}[tr][wo]{0,2}n(?!ian)|m+e*t+e*r+sper[a-z]*these$")
_ENDS_A_NUMBER_RE = re.compile(r"n[eouw]{1,4}[tr][wo]{0,2}n|[a-z]{0,6}?m+e*t+e*r|kilogram")
# The corpus also writes "two meters per velocity", naming no time unit; the
# duration is then in seconds. Only the phrase that follows there may follow
# ("velawcitee um for", "velawcite in the sea"): a word in its place may be a
# mangled unit ("per velocity mintue for").
_RATE_WITHOUT_UNIT = "vel"
_DEFAULT_RATE_UNIT = "sec"
_RATE_UNIT = r"per(second|sec|minute|min|hour|vel[aeow]{1,4}cit[ey]+(?=um|in|for))"
_RATE_UNIT_RE = re.compile(_RATE_UNIT)
# The rate's own "per": "meters per", "centimeters per", "cmenters per".
_RATE_PER_RE = re.compile(r"[a-z]{0,12}?" + _RATE_UNIT)
# A number the collapse joined over other words ("five meters, then at five").
_REPEATED_NUMBER_RE = re.compile(r"(.{3,}).*\1$|then|and")
_LONGEST_PLAIN_NUMBER = 14
# What follows a "for" that a number word swallowed: ten, two, twelve, twenty,
# three, thirty or a lone "t". "ty" and "thy" are the rest of forty.
_NUMBER_AFTER_FOR_RE = re.compile(r"te|tw|to|th(?!y)|t$")
_TEEN_RE = re.compile(r"teen+")
_FOURTEEN_WITHOUT_U_RE = re.compile(r"foo?rteen+")
# The noun written twice, the second time mangled: "two lobster lobors".
_DOUBLED_LOBSTERS_RE = re.compile(r"lobsterlob[a-z]{1,5}s")

# Question-tail cue words that imply an operation over the two operands when
# no explicit operation sits between them. "sum"/"combined" live here rather
# than in _OP_WORDS: all nine corpus occurrences are trailing question cues
# ("what is the combined force?"), never between-operand operators — and as
# operators they aborted challenges where a split "swims um" merged into a
# spurious leading "sum". "product"/"times"/"multiplied" stay _OP_WORDS and
# are reclassified by position in _resolve.
_ADDITIVE_CUES = {"total", "sum", "combined"}

# Safe continuation material directly after the second operand of an implicit
# add: the question itself may follow instead of a unit word.
_QUESTION_WORDS = {"what", "whats", "how"} | _ADDITIVE_CUES

# Fuzzy matching floors: a number word may be recovered at edit distance 1
# from its CANONICAL spelling only when the merged token is >= 4 letters
# ("trwo" -> two, "fife" -> five, but never a 3-letter prose token like
# "for" -> four), an operation verb only when token and word are >= 6
# letters. Targets are the canonical (uncollapsed) spellings: comparing
# against collapsed lexicon keys would grant double-lettered words a free
# extra edit ("there" is one edit from collapsed "thre" but two from
# "three").
_FUZZY_MIN_TOKEN = 4
_FUZZY_MIN_OP = 6
# Round 7: a LONG merged token (>= 6 letters) may additionally be recovered
# at edit distance 1 from the COLLAPSED canonical spelling — the corpus
# combines misspelling with letter doubling inside a split word ("fowr teen"
# merges to "fowrten": two edits from "fourteen" but one from its collapsed
# form "fourten"). Operation verbs already compare against their collapsed
# form; this extends the same treatment to number words, with a higher floor
# than _FUZZY_MIN_TOKEN because the collapsed target is one edit "cheaper".
_FUZZY_MIN_NUM_COLLAPSED = 6

# Round 9: floors for the broken tens+unit compound guard. These reach BELOW
# _FUZZY_MIN_TOKEN, which is only safe because the guard is bound to one
# position — the slot where a compound's other half belongs. Run globally, a
# three-letter tier would fire on "the" and silence most of the corpus.
_MIN_COMPOUND_SLOT_TOKEN = 3
_MIN_TENS_SLOT_RESIDUE = 5
# Round 10: "th irrttyy w o" — the run of t's was shared between the two words
# and the collapse left the second one headless.
_TWO_WITHOUT_ITS_T = "wo"

# How many atoms the unit-phrase guard may merge when comparing the noun after
# a symbol with the noun after the other operand. Two covers the corpus's
# splitting ("new tons"); more would start swallowing scene prose into a
# "unit noun" and abstain on real products.
_MAX_UNIT_PHRASE_ATOMS = 2

# How many atoms past the second operand a postfix operator may sit and still
# bind to it ("twelve <unit> less", "three times <that>") — one intervening
# unit/filler atom, no more. A farther trailing operation word is question
# framing ("... how many less?"), which must not be read as the operator.
_POSTFIX_ADJACENCY = 2

# Common prose words that sit one edit from a number word and would
# otherwise be misread as operands ("then" -> ten, "once"/"ones"/"none" ->
# one, "fight"/"right" and the rest of the -ight family -> eight; the corpus
# says "dominance fight" in 40 of 601 challenges and "right claw" in 5).
# Corpus-checked via the replay harness.
_FUZZY_STOPWORDS = {
    "then",
    "once",
    "ones",
    "none",
    "there",
    "fight",
    "fights",
    "right",
    "light",
    "might",
    "night",
    "sight",
    "tight",
    "weight",
    # Round 8: the restatement phrasing "speed is twenty three" merges
    # "speed is" into "speedis", whose COLLAPSED form "spedis" is one edit
    # from the collapsed op "speds" ("speeds") — turning a prose
    # restatement into a spurious gap operation (live wrong: 23 was counted
    # twice and 53.00 submitted for a 23 + 7 challenge). Stopwords compare
    # against the collapsed merged token, hence the collapsed spelling.
    "spedis",
    # Round 9: consulted by the broken-compound guard, which reaches below
    # _FUZZY_MIN_TOKEN and so meets short prose words the fuzzy matcher never
    # sees. "the" collapses to "the", one edit from collapsed "three"
    # ("thre"); "ton" is one edit from "ten" (and a unit noun, so it sits
    # exactly where the guard looks). Verified no-ops for _match_fuzzy — every
    # entry is below its floors — so naming them here costs no coverage and
    # makes the guard's blast radius explicit rather than incidental.
    "the",
    "ton",
    "tons",
    # Round 10: one transposition from collapsed "three" ("thre").
    "ther",
}

# Round 8: the decimal connective ("five point five"). A single word, not a
# family — kept out of the op/cue lexicons because it composes VALUES (one
# operand from two number events) rather than combining operands.
_POINT_WORD = "point"

# One atom per scan step: a run of letters OR a single signal-operator
# symbol, in textual order. Other punctuation (obfuscation noise) is dropped,
# but operator symbols keep their position relative to the number words.
_ATOM_RE = re.compile(r"[a-z]+|[+*]")
# A signal symbol with letters flush on both sides ("cla*w", "reduc+ing").
_FLUSH_SYMBOL_RE = re.compile(r"([a-z]+)[+*]([a-z]+)")


_REPEAT_RE = re.compile(r"(.)\1+")


def _collapse_repeats(text: str) -> str:
    """Collapse every run of an identical character to one (``aa`` -> ``a``).

    This neutralises the obfuscator's letter doubling (``twennty`` ->
    twenty). Number/operation lexicons are keyed on collapsed forms so both
    clean and letter-doubled spellings compare consistently.
    """
    return _REPEAT_RE.sub(r"\1", text)


_CANONICAL_NUMBERS = {**_UNITS, **_TEENS, **_TENS}
_NUMBER_WORDS = {_collapse_repeats(word): value for word, value in _CANONICAL_NUMBERS.items()}
_TENS_VALUES = frozenset(_TENS.values())
_UNIT_SUFFIXES = tuple(_collapse_repeats(word) for word in _UNITS if word != "zero")
# Round 10: tens+unit written with no atom boundary between the halves
# ("twen tythree", "thirt yt wo"). No split of the atoms yields "twenty" and
# "three" separately, so the halves used to be lost or misread ("twen" is one
# edit from "ten"). _event_from splits the value back into its two events.
_COMPOUND_WORDS = {
    _collapse_repeats(tens + unit): tens_value + unit_value
    for tens, tens_value in _TENS.items()
    for unit, unit_value in _UNITS.items()
    if unit_value
}
# Round 10: scene words the obfuscator splits into fragments that look like
# numbers: "an te nna" ("tena" -> ten), "f ight" ("ight" -> eight), "per hour"
# ("hour" -> four), "cen times" for centimetres ("times" -> multiply),
# "a d ominance" ("ad" -> add). Matched
# whole and consumed without an event. Collapsed spellings.
_SCENE_WORDS = {
    "adominance",
    "antena",
    "antenas",
    "centimes",
    "fight",
    "fights",
    "hour",
    "hours",
}
_OP_TOKENS = {_collapse_repeats(word): op for word, op in _OP_WORDS.items()}
# Round 10: see _atomise. Nouns a flush symbol was seen to split, and words
# after which a symbol cannot be an operator. "molting" is the corpus's
# participle in "the molting* claw". Collapsed spellings.
_SYMBOL_SPLIT_NOUNS = {"claw", "claws"}
_NOUN_INTRODUCERS = {"the", "other", "ther", "another", "how", "what", "molting"}
_PHRASE_END = "molting"
# Collapsed token -> canonical word, for the few rules keyed on the exact
# verb ("add" imperative vs "more" framing). Collapsed keys are unique
# across _OP_WORDS ("add" -> "ad", "adds" -> "ads").
_OP_TOKEN_WORDS = {_collapse_repeats(word): word for word in _OP_WORDS}
_AND_COLLAPSED = _collapse_repeats("and")
_CUE_TOKEN_WORDS = {_collapse_repeats(word): word for word in _ADDITIVE_CUES}
_MARKER_TOKENS = {_collapse_repeats(word) for word in _MUL_MARKER_WORDS}
_POSSESSED_COUNT_SUFFIXES = tuple(
    _collapse_repeats(subject + verb)
    for subject in _SAME_SUBJECT_WORDS
    for verb in _POSSESSION_VERBS
)
_QUESTION_TOKENS = {_collapse_repeats(word) for word in _QUESTION_WORDS}

# Longest candidate a merge can produce: the longest canonical word plus the
# one extra character fuzzy matching tolerates. Compared against the
# COLLAPSED merged token (letter doubling can make the raw run arbitrarily
# longer, so a raw-length bound would blind the scanner to doubled words).
_MAX_TOKEN_LEN = (
    max(len(word) for word in (*_CANONICAL_NUMBERS, *_OP_WORDS, *_MUL_MARKER_WORDS)) + 1
)
# Fragment-count cap for one merge: the corpus splits a word across at most
# ~6 fragments; 12 leaves margin while bounding scan cost on adversarial
# many-atom input.
_MAX_MERGE_ATOMS = 12


class _Abstain(Exception):
    """Internal signal: the challenge is ambiguous — fail closed to None."""


def _within_one_edit(a: str, b: str) -> bool:
    """True when Levenshtein distance between ``a`` and ``b`` is exactly 1."""
    la, lb = len(a), len(b)
    if abs(la - lb) > 1 or a == b:
        return False
    if la == lb:
        return sum(x != y for x, y in zip(a, b, strict=False)) == 1
    if la > lb:
        a, b, la, lb = b, a, lb, la
    # ``b`` is one longer: skip exactly one character of ``b``.
    i = 0
    while i < la and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1 :]


def _within_one_swap(a: str, b: str) -> bool:
    """True when ``a`` and ``b`` differ by exactly one ADJACENT transposition.

    Round 8: the obfuscator's vowel scrambling produces ``duobles`` for
    ``doubles`` — Damerau distance 1 but Levenshtein distance 2, invisible to
    ``_within_one_edit``. Used only for multiplicative marker words, whose
    misread costs a wrong operator, never a wrong operand.
    """
    if len(a) != len(b) or a == b:
        return False
    diffs = [i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y]
    return (
        len(diffs) == 2
        and diffs[1] == diffs[0] + 1
        and a[diffs[0]] == b[diffs[1]]
        and a[diffs[1]] == b[diffs[0]]
    )


class _NumEvent(NamedTuple):
    value: int
    is_tens: bool
    atom_start: int
    atom_end: int


class _OpEvent(NamedTuple):
    op: str
    atom_index: int
    is_symbol: bool
    # Canonical lexicon word that produced this event (None for symbol ops
    # and fuzzy matches). Only exact-match words drive word-keyed rules
    # (the "add" imperative), so fuzzy recovery does not need to carry one.
    word: str | None = None


class _AndEvent(NamedTuple):
    atom_index: int


class _CueEvent(NamedTuple):
    atom_index: int
    word: str


class _MulMarkerEvent(NamedTuple):
    atom_index: int


class _PointEvent(NamedTuple):
    atom_index: int


_Event = _NumEvent | _OpEvent | _AndEvent | _CueEvent | _MulMarkerEvent | _PointEvent


class _Operand(NamedTuple):
    # int for whole numbers; Decimal once a "point" composition merged a
    # fractional part in (round 8). _compute_chain already folds through
    # Decimal either way.
    value: int | Decimal
    atom_start: int
    atom_end: int


def _atomise(normalized: str) -> list[str]:
    """Letter runs and signal symbols in order, without the symbols that are noise.

    Round 10: two positions make a ``+``/``*`` noise rather than an operator.
    Inside one word ("cla*w", "in*creases", "reduc+ing") the two halves spell
    a known word together; after a word that only introduces a noun phrase
    ("the other* claw", "how* much") no quantity stands on the symbol's left.
    "after molting * three" is the exception: molting ends a phrase there.
    """

    def rejoin(match: re.Match[str]) -> str:
        joined = _collapse_repeats(match[1] + match[2])
        known = joined in _OP_TOKENS or joined in _SYMBOL_SPLIT_NOUNS
        return f"{match[1]} {match[2]}" if known else match[0]

    atoms: list[str] = []
    raw = _ATOM_RE.findall(_FLUSH_SYMBOL_RE.sub(rejoin, normalized))
    for index, atom in enumerate(raw):
        if (
            atom in _SYMBOL_OPS
            and (words := {_collapse_repeats("".join(atoms[-n:])) for n in (1, 2, 3)})
            & _NOUN_INTRODUCERS
            and not (_PHRASE_END in words and _quantity_starts_at(raw, index + 1))
        ):
            continue
        atoms.append(atom)
    return atoms


def _quantity_starts_at(atoms: list[str], start: int) -> bool:
    """Whether a number follows ("molting * three") that is not "one claw"."""
    if _collapse_repeats("".join(atoms[start:])).startswith("one" + _CLAW_NOUN):
        return False
    return any(
        token in _NUMBER_WORDS or token in _COMPOUND_WORDS
        for token in _merge_candidates(atoms, start, len(atoms))
    )


def code_parse_challenge(challenge_text: str) -> str | None:
    """Parse the finite CAPTCHA grammar deterministically.

    Returns the answer formatted to two decimals (e.g. ``"44.00"``) only when
    the operands and operations recovered from the challenge interleave into
    exactly one unambiguous computation; otherwise ``None`` so the LLM solver
    chain runs.
    """
    if not challenge_text or len(challenge_text) > _MAX_INPUT:
        return None
    normalized = challenge_text.lower().replace("0", "o")
    atoms = _atomise(normalized)
    try:
        scanned = _scan(atoms)
        _poison_broken_tens_compound(scanned, atoms)
        spoken = _dedup_numbers(_drop_retracted_numbers(_drop_prose_folds(scanned), atoms))
        # After the duplicate collapse: the "one claw" between "five newtons"
        # and "five newtons" is what shows they are two quantities.
        events = _drop_determiner_numbers(spoken, atoms)
        operands = _compose_operands(events, atoms)
        operands = _dedup_operands(_apply_points(operands, events, atoms), events, atoms)
        return _resolve(operands, events, atoms)
    except _Abstain:
        return None


class _Lexeme(NamedTuple):
    kind: str
    value: int | str | None = None
    # Canonical lexicon word behind the match, where a rule needs it
    # (op imperatives, cue "sum"); None for fuzzy ops and non-word kinds.
    word: str | None = None


def _match_exact(token: str) -> _Lexeme | None:
    """Look up a collapsed merged token in the exact lexicons."""
    if token in _NUMBER_WORDS:
        return _Lexeme("num", _NUMBER_WORDS[token])
    if token in _COMPOUND_WORDS:
        return _Lexeme("num", _COMPOUND_WORDS[token])
    if token in _SCENE_WORDS:
        return _Lexeme("scene")
    if token in _OP_TOKENS:
        return _Lexeme("op", _OP_TOKENS[token], _OP_TOKEN_WORDS[token])
    if token == _AND_COLLAPSED:
        return _Lexeme("and")
    if token in _CUE_TOKEN_WORDS:
        return _Lexeme("cue", None, _CUE_TOKEN_WORDS[token])
    if token in _MARKER_TOKENS:
        return _Lexeme("mark")
    if token == _POINT_WORD:
        return _Lexeme("point")
    return None


# Canonical + collapsed spellings of the fuzzy-matchable lexicons, derived once
# at import. They are constant, and _match_fuzzy probes up to a dozen merge
# candidates per unmatched atom, so re-collapsing ~45 op words per token was the
# parser's hottest work (measured: 1,214 collapses per solve before this).
_FUZZY_OP_FORMS = tuple(
    (word, _collapse_repeats(word), op)
    for word, op in _OP_WORDS.items()
    if len(word) >= _FUZZY_MIN_OP
)
_FUZZY_MARKER_FORMS = tuple(
    (word, _collapse_repeats(word)) for word in _MUL_MARKER_WORDS if len(word) >= _FUZZY_MIN_OP
)


def _fuzzy_number_matches(token: str) -> set[tuple[str, int | str]]:
    """Number readings of ``token`` at edit distance 1, over both tiers."""
    results: set[tuple[str, int | str]] = set()
    if len(token) >= _FUZZY_MIN_TOKEN:
        for word, value in _CANONICAL_NUMBERS.items():
            if _within_one_edit(token, word):
                results.add(("num", value))
    if len(token) >= _FUZZY_MIN_NUM_COLLAPSED:
        # Misspelling combined with letter doubling ("fowr teen" ->
        # "fowrten"): one edit from the collapsed canonical spelling
        # (_NUMBER_WORDS is already keyed on collapsed forms). The higher
        # floor keeps short prose tokens out (the collapsed target is one
        # edit "cheaper" than the canonical one).
        for collapsed_word, value in (*_NUMBER_WORDS.items(), *_COMPOUND_WORDS.items()):
            if _within_one_edit(token, collapsed_word):
                results.add(("num", value))
    if len(token) >= _FUZZY_MIN_TOKEN:
        # Round 10: one adjacent transposition of the collapsed spelling
        # ("trheee" -> "trhe", "thrity", "tihrty"). Plain edit distance scores
        # these 2, so they used to vanish and leave a confident wrong answer.
        for collapsed_word, value in _NUMBER_WORDS.items():
            if _within_one_swap(token, collapsed_word):
                results.add(("num", value))
    return results


def _fuzzy_op_matches(token: str) -> set[tuple[str, int | str]]:
    """Operation-verb and multiplicative-marker readings of ``token``."""
    results: set[tuple[str, int | str]] = set()
    if len(token) < _FUZZY_MIN_OP:
        return results
    # Ops also compare against their collapsed form: a doubled AND
    # misspelled verb ("accellarates" -> "acelarates") is two edits from
    # the canonical spelling but one from the collapsed one. Numbers get
    # the same treatment only above _FUZZY_MIN_NUM_COLLAPSED — they
    # become operands, where a false positive is a wrong submitted
    # answer, not just a wrong verb reading.
    for word, collapsed_word, op in _FUZZY_OP_FORMS:
        if _within_one_edit(token, word) or _within_one_edit(token, collapsed_word):
            results.add(("op", op))
    # Round 8: multiplicative markers were exact-match only, so a
    # transposed "duoubbles" (collapsed: "duobles") dropped silently
    # and a product read as an implicit add. Markers additionally
    # accept one adjacent transposition (_within_one_swap): the misread
    # cost is bounded to the operator, and the surviving grammar
    # position rules (gap / adjacency) still gate where it applies.
    for word, collapsed_word in _FUZZY_MARKER_FORMS:
        if (
            _within_one_edit(token, word)
            or _within_one_edit(token, collapsed_word)
            or _within_one_swap(token, word)
            or _within_one_swap(token, collapsed_word)
        ):
            results.add(("mark", "mark"))
    return results


def _match_fuzzy(token: str) -> _Lexeme | None:
    """Recover a homophone-misspelled number word or operation verb.

    Edit distance exactly 1 after collapse, with per-kind length floors.
    All candidates must agree on one result (value or operator); two
    different plausible readings poison the whole parse (raises _Abstain)
    rather than letting either reading win — the corpus shows a silently
    dropped number word produces a confident wrong answer.
    """
    if token in _FUZZY_STOPWORDS:
        return None
    results = _fuzzy_number_matches(token) | _fuzzy_op_matches(token)
    if not results:
        # Round 8: a 4-5 letter token one edit from a COLLAPSED number word
        # sits below _FUZZY_MIN_NUM_COLLAPSED and used to drop silently
        # ("thyree" -> "thyre", "qthreee" -> "qthre", both one edit from
        # "thre") — the exact silent-drop failure mode that produces a
        # confident wrong answer. Too short to recover safely (the
        # collapsed target is one edit "cheaper"), so poison the parse
        # instead: abstain, and the LLM chain still runs. This tier only
        # fires when nothing else matched — a canonical-tier recovery
        # ("fife" -> five) keeps winning.
        if _FUZZY_MIN_TOKEN <= len(token) < _FUZZY_MIN_NUM_COLLAPSED:
            for collapsed_word in _NUMBER_WORDS:
                if _within_one_edit(token, collapsed_word):
                    raise _Abstain
        return None
    if len(token) < _FUZZY_MIN_NUM_COLLAPSED and any(kind == "num" for kind, _ in results):
        # Round 10: "fiftee" ("fifte") is one edit from canonical "fifty" and
        # equally one from collapsed "fiften"; the canonical tier alone saw
        # only the fifty. Add the second reading so the check below abstains.
        results |= {
            ("num", value)
            for collapsed_word, value in _NUMBER_WORDS.items()
            if _within_one_edit(token, collapsed_word)
        }
    if ("num", _TEENS["ten"]) in results and token.endswith("rten"):
        # Round 10: "rt een" is the end of a mangled thirteen or fourteen
        # ("foorw u rt een"), not a ten with a letter added.
        raise _Abstain
    if len(results) > 1:
        # Deliberate: ambiguity at the longest merge length abandons the
        # whole parse instead of backing off to a shorter merge — a shorter
        # reading that "works" around a poisoned token is exactly the
        # silent-drop failure mode this rule exists to prevent.
        raise _Abstain
    kind, matched = next(iter(results))
    return _Lexeme(kind, matched)


def _merge_candidates(atoms: list[str], start: int, total: int) -> list[str]:
    """Candidate tokens at ``start``, one per merge length, shortest first.

    Collapsed concatenations of whole consecutive atoms, never crossing an
    operator symbol, capped by fragment count and by collapsed length (raw
    length is meaningless under letter doubling).
    """
    run_tokens: list[str] = []
    merged_raw = ""
    run_end = start
    while (
        run_end < total and atoms[run_end] not in _SYMBOL_OPS and len(run_tokens) < _MAX_MERGE_ATOMS
    ):
        merged_raw += atoms[run_end]
        token = _collapse_repeats(merged_raw)
        if len(token) > _MAX_TOKEN_LEN:
            break
        run_tokens.append(token)
        run_end += 1
    return run_tokens


def _event_from(result: _Lexeme, start: int, last: int) -> list[_Event]:
    """The events a lexicon match stands for, at atom span ``start..last``.

    A fused tens+unit compound yields both halves over the same span, so the
    duplicate collapse and the operand composition see the same stream as for
    the two-word spelling. A scene word yields nothing.
    """
    if result.kind == "scene":
        return []
    if result.kind == "num" and isinstance(result.value, int):
        tens, unit = result.value - result.value % 10, result.value % 10
        if tens in _TENS_VALUES and unit:
            return [_NumEvent(tens, True, start, last), _NumEvent(unit, False, start, last)]
        return [_NumEvent(result.value, result.value in _TENS_VALUES, start, last)]
    if result.kind == "op" and isinstance(result.value, str):
        return [_OpEvent(result.value, start, False, result.word)]
    if result.kind == "and":
        return [_AndEvent(start)]
    if result.kind == "mark":
        return [_MulMarkerEvent(start)]
    if result.kind == "point":
        return [_PointEvent(start)]
    return [_CueEvent(start, result.word or "")]


def _scan(atoms: list[str]) -> list[_Event]:
    """Tokenise into ordered number / operation / connective / cue events.

    Lexicon words are reconstructed by greedy whole-token merging of
    consecutive letter atoms (longest merge first, never crossing an operator
    symbol, bounded by the longest lexicon word). Exact matches win; fuzzy
    recovery runs only where no exact merge matched.
    """
    events: list[_Event] = []
    i = 0
    total = len(atoms)
    while i < total:
        symbol_op = _SYMBOL_OPS.get(atoms[i])
        if symbol_op is not None:
            events.append(_OpEvent(symbol_op, i, True))
            i += 1
            continue

        run_tokens = _merge_candidates(atoms, i, total)
        matched = False
        for matcher in (_match_exact, _match_fuzzy):
            for length in range(len(run_tokens), 0, -1):
                result = matcher(run_tokens[length - 1])
                if result is None:
                    continue
                events.extend(_event_from(result, i, i + length - 1))
                i += length
                matched = True
                break
            if matched:
                break
        if not matched:
            i += 1
    return events


def _event_atoms(events: list[_Event]) -> set[int]:
    """Every atom index already claimed by a recognized lexeme."""
    claimed: set[int] = set()
    for event in events:
        if isinstance(event, _NumEvent):
            claimed.update(range(event.atom_start, event.atom_end + 1))
        else:
            claimed.add(event.atom_index)
    return claimed


def _near_a_lost_unit(token: str) -> bool:
    """Whether a compound-slot residue is a unit word two edits away.

    Round 10: "twenty grhee meters", "twenty twheree centimeters" and "twenty
    fivou r meters" answered on the twenty. A deletion or an adjacent swap may
    precede the one edit. Residues of four letters reach only "three", whose
    "h" no unit noun holds; from five letters on, every unit word of four or
    more is in range.
    """
    if len(token) < _FUZZY_MIN_TOKEN or token in _FUZZY_STOPWORDS:
        return False
    targets = [w for w in _UNIT_SUFFIXES if len(w) >= 4 and (w == "thre" or len(token) >= 5)]
    if "h" not in token:
        targets = [w for w in targets if w != "thre"]
    neighbours = {token[:i] + token[i + 1 :] for i in range(len(token))}
    neighbours |= {
        token[:i] + token[i + 1] + token[i] + token[i + 2 :] for i in range(len(token) - 1)
    }
    return any(_within_one_edit(n, w) for n in neighbours for w in targets)


def _near_a_number_word(token: str) -> bool:
    """Whether a collapsed token is one edit from some collapsed number word."""
    return any(_within_one_edit(token, word) for word in _NUMBER_WORDS)


def _poison_broken_tens_compound(events: list[_Event], atoms: list[str]) -> None:
    """Abstain when a tens+unit compound lost one half to the obfuscator.

    Round 9. ``_scan`` merges whole atoms and drops what it cannot match, so
    a mangled half of a two-word number does not fail loudly — it vanishes,
    and the surviving half becomes the operand. Two live wrongs came from
    exactly this: "twenty treee meters ... slows by seven" answered 13.00
    (20 - 7) because "treee" collapses to "tre", three letters, below every
    fuzzy tier; "trween t hree ... increases by five" answered 8.00 (3 + 5)
    because "trween" is two edits from every number word and simply went
    away. Both are the round-8 near-miss doctrine one size down: a token that
    is nearly a number poisons the parse rather than being guessed into a
    value — and a token that ate a number must not leave the parse looking
    complete.

    The three-letter floor is safe here only because it is bound to a
    position: the slot where the compound's other half belongs.

    Arms A and B differ in how much they actually verify. Arm A confirms a
    tens word is present and only then judges the residue beside it. Arm B
    cannot: ``trwen`` is two edits from every number word, so nothing proves
    the vanished token was ever a tens word. It is a positional heuristic —
    a split single-digit operand opening the challenge behind a long
    unmatched residue — and its four conjuncts are corpus-tuned bounds on
    that shape, not evidence about what the residue meant. Round 10 added
    arm C (a readable suffix of the lost half) and the lost "point".
    """
    claimed = _event_atoms(events)
    _poison_arm_a(events, atoms, claimed)
    _poison_arm_b(events, atoms, claimed)
    _poison_arm_c(events, atoms, claimed)
    _poison_lost_point(events, atoms, claimed)


def _poison_arm_a(events: list[_Event], atoms: list[str], claimed: set[int]) -> None:
    """Arm A — the unit half is garbled: a tens word, then a short residue
    that is nearly a number ("twenty" + "tre").

    The only arm that verifies what it saw: a tens word IS present, and the
    residue is judged in the slot right beside it.
    """
    fused = {e.atom_end for e in events if isinstance(e, _NumEvent) and not e.is_tens}
    for event in events:
        if not isinstance(event, _NumEvent) or not event.is_tens or event.atom_end in fused:
            # A fused compound ("twen tythree") already holds its unit half.
            continue
        slot = event.atom_end + 1
        if slot >= len(atoms) or slot in claimed:
            continue
        token = _collapse_repeats(atoms[slot])
        split = token if slot + 1 in claimed else _collapse_repeats("".join(atoms[slot : slot + 2]))
        if split == _TWO_WITHOUT_ITS_T or _near_a_lost_unit(split):
            raise _Abstain
        if token in _FUZZY_STOPWORDS or len(token) < _MIN_COMPOUND_SLOT_TOKEN:
            continue
        if _near_a_number_word(token) or _near_a_lost_unit(token):
            raise _Abstain


def _poison_arm_b(events: list[_Event], atoms: list[str], claimed: set[int]) -> None:
    """Arm B — shape only.

    ``trween`` collapses to ``trwen``, two edits from every number word and
    every collapsed form, so no widening of the fuzzy tiers reaches it and
    nothing here can confirm it was a tens word at all. What the guard
    actually matches is the leftover silhouette: a split unit half
    ("t" + "hree" = 3) opening the challenge with a long unmatched residue
    in front of it.

    All four conjuncts are load-bearing against the corpus: without the
    first-operand restriction three correct answers die on trailing verbs
    ("applies", "strikes", "exert"); without the single-digit bound, 53;
    and admitting two-letter fragments costs nine more.
    """
    nums = [e for e in events if isinstance(e, _NumEvent)]
    if not nums:
        return
    first = nums[0]
    if not 1 <= first.value <= 9 or first.atom_end == first.atom_start:
        return
    # Collapsed, not raw: letter doubling is a first-class obfuscation layer,
    # so the split fragment arrives as "t" or "tt" indifferently and a raw
    # length check would let "trween tt hree" walk out with 8.00 — the exact
    # answer this arm exists to stop (found by codex-review). Everything else
    # in this module compares collapsed forms; this line was the outlier.
    if len(_collapse_repeats(atoms[first.atom_start])) != 1:
        return
    before = first.atom_start - 1
    if before < 0 or before in claimed:
        return
    if len(_collapse_repeats(atoms[before])) >= _MIN_TENS_SLOT_RESIDUE:
        raise _Abstain


def _poison_arm_c(events: list[_Event], atoms: list[str], claimed: set[int]) -> None:
    """Arm C — the suffix of a lost half is still readable.

    Round 10. "thwreetyy five" answered on the five, "thirrty yexesix" on the
    thirty: the lost half is out of edit range, but it still ends like a tens
    word ("-ty", or the split-off "ry" of "s hirt ry") directly before a unit,
    or ends in a unit word directly after a tens word. A unit that already has
    its tens word lost nothing, and "velocity five" is prose.
    """
    for previous, event in zip([None, *events], events, strict=False):
        if not isinstance(event, _NumEvent):
            continue
        if not event.is_tens and isinstance(previous, _NumEvent) and previous.is_tens:
            continue
        slot = event.atom_end + 1 if event.is_tens else event.atom_start - 1
        if not 0 <= slot < len(atoms) or slot in claimed:
            continue
        token = _collapse_repeats(atoms[slot])
        if event.is_tens:
            lost = any(token.endswith(unit) for unit in _UNIT_SUFFIXES)
        else:
            run_up = _collapse_repeats("".join(atoms[max(0, slot - 2) : slot + 1]))
            lost = (
                1 <= event.value <= 9
                and (token.endswith("ty") or token == "ry")
                and not run_up.endswith("city")
            )
        if lost:
            raise _Abstain


def _poison_lost_point(events: list[_Event], atoms: list[str], claimed: set[int]) -> None:
    """Abstain on a decimal whose "point" lost a letter to the word before it.

    Round 10: "f iv ep oint f iv e" reads five, "oint", five; the two fives
    collapse to one and 5.5 turned into 5.
    """
    for left, right in zip(events, events[1:], strict=False):
        if isinstance(left, _NumEvent) and isinstance(right, _NumEvent):
            gap = range(left.atom_end + 1, right.atom_start)
            if any(
                i not in claimed and _collapse_repeats(atoms[i]) == _POINT_WORD[1:] for i in gap
            ):
                raise _Abstain


def _drop_retracted_numbers(events: list[_Event], atoms: list[str]) -> list[_Event]:
    """Drop a quantity the sentence takes back ("adds twenty? noo sorry seven").

    Round 10. Twin: "twelf ten oum sorry its fifteen" was accepted on the
    fifteen. The run of number words ending within two atoms of "sorry" goes;
    numbers further back stay. The corrected number must be the next event:
    "twenty newtons, sorry, AND another claw exerts seven" takes nothing back.
    """
    kept = list(events)
    for index, atom in enumerate(atoms):
        if _collapse_repeats(atom) != "sory":
            continue
        later = next((e for e in kept if _event_span(e)[0] > index), None)
        if not isinstance(later, _NumEvent):
            continue
        edge = index - _POSTFIX_ADJACENCY
        for event in reversed([e for e in kept if _event_span(e)[1] < index]):
            if not isinstance(event, _NumEvent) or event.atom_end < edge:
                break
            kept.remove(event)
            edge = event.atom_start - 1
    return kept


def _drop_prose_folds(events: list[_Event]) -> list[_Event]:
    """Keep "fold(s)" as a product only directly after a number ("two fold").

    Elsewhere it is a verb: "exerts thirty newtons then folds".
    """
    number_ends = {e.atom_end for e in events if isinstance(e, _NumEvent)}
    return [
        e
        for e in events
        if not (
            isinstance(e, _OpEvent)
            and e.word in _FOLD_WORDS
            and e.atom_index - 1 not in number_ends
        )
    ]


def _drop_determiner_numbers(events: list[_Event], atoms: list[str]) -> list[_Event]:
    """Drop number words that name a thing instead of measuring one.

    Round 10. "forty nootons with ONE CLAW and thirty five with the other"
    compounded to 41 + 35, and "what is the product of THESE TWO quirky signs"
    multiplied by a third operand. "one" directly before the singular "claw"
    says which claw; "two" in "of these two" or "multiply these two" counts
    the operands already given ("these three lobsters" counts lobsters, and
    stays). The "one" of "thirty one claw newtons" is the unit half of the
    quantity, and the one after an operation ("loses one claw") is a quantity
    too.
    """
    kept: list[_Event] = []
    for previous, event in zip([None, *events], events, strict=False):
        if isinstance(event, _NumEvent):
            # "from one claw" stays out: the pinned wild-guess fixture in
            # TestReasoningFallbackRegression must keep falling past this parser.
            names_a_claw = (
                event.value == 1
                and _noun_after(atoms, event.atom_end, _CLAW_NOUN)
                and _atom_before(atoms, event.atom_start) != "from"
                and not _changes_by(previous, event)
                and not _completes_a_tens_word(previous, event, atoms)
                and not _CLAW_UNIT_RE.match("".join(atoms[event.atom_end + 1 :]))
            )
            run_up = _collapse_repeats("".join(atoms[: event.atom_start]))
            counts_the_operands = (
                event.value == 2
                and run_up.endswith(_GIVEN_PAIR_RUN_UPS)
                and not _noun_after(atoms, event.atom_end, _COUNT_NOUN)
            )
            if names_a_claw or counts_the_operands:
                continue
        kept.append(event)
    return kept


def _changes_by(previous: _Event | None, event: _NumEvent) -> bool:
    """Whether an operation word stands directly before the number."""
    return (
        isinstance(previous, _OpEvent)
        and not previous.is_symbol
        and _event_span(previous)[1] == event.atom_start - 1
    )


def _completes_a_tens_word(previous: _Event | None, event: _NumEvent, atoms: list[str]) -> bool:
    """Whether only filler separates ``event`` from a tens word before it."""
    return (
        isinstance(previous, _NumEvent)
        and previous.is_tens
        and all(
            _collapse_repeats(atom) in _FILLER_ATOMS
            for atom in atoms[previous.atom_end + 1 : event.atom_start]
        )
    )


def _dedup_numbers(events: list[_Event]) -> list[_Event]:
    """Drop a number event that immediately repeats the previous one.

    The obfuscator writes a number word twice (a split form followed by a
    clean repeat: ``tw ellv e twelve``, ``thirty two two``). Only *directly*
    consecutive equal values collapse — an operation, "and", or cue event
    BETWEEN the two equal values keeps both (``forty + seven + seven`` stays
    a chain, while in ``forty + seven ... seven`` the two sevens are still
    directly consecutive in the event stream and collapse, reading 47).
    """
    deduped: list[_Event] = []
    for event in events:
        previous = deduped[-1] if deduped else None
        if (
            isinstance(event, _NumEvent)
            and isinstance(previous, _NumEvent)
            and previous.value == event.value
            and previous.is_tens == event.is_tens
        ):
            # Keep one event spanning both occurrences, so downstream
            # atom-adjacency guards look past the duplicate.
            deduped[-1] = previous._replace(atom_end=event.atom_end)
            continue
        deduped.append(event)
    return deduped


def _compose_operands(events: list[_Event], atoms: list[str]) -> list[_Operand]:
    """Fold number events into operands, compounding tens + unit.

    A unit word (1-9) merges onto a directly preceding tens word only when no
    other event intervened ("thirty six" -> 36, while "thirty plus five" and
    "thirty and five" stay separate operands). Unmatched prose atoms carry no
    event and therefore never interrupt the compound (``forty antenna plus
    two`` still reads forty). A measure unit does end the number: "forty
    newtons while two lobsters" is not 42, and what the two counts is not
    modeled, so it abstains.
    """
    operands: list[_Operand] = []
    pending: _NumEvent | None = None
    interrupted = False

    def flush() -> None:
        nonlocal pending, interrupted
        if pending is not None:
            operands.append(_Operand(pending.value, pending.atom_start, pending.atom_end))
        pending = None
        interrupted = False

    for event in events:
        if not isinstance(event, _NumEvent):
            if pending is not None:
                interrupted = True
            continue
        if event.is_tens:
            flush()
            pending = event
        elif pending is not None and 1 <= event.value <= 9 and not interrupted:
            between = _collapse_repeats(
                "".join(atoms[pending.atom_end + 1 : event.atom_start]),
            )
            if _ENDS_A_NUMBER_RE.match(between):
                raise _Abstain
            operands.append(
                _Operand(pending.value + event.value, pending.atom_start, event.atom_end)
            )
            pending = None
            interrupted = False
        else:
            flush()
            operands.append(_Operand(event.value, event.atom_start, event.atom_end))
    flush()
    return operands


def _event_span(event: _Event) -> tuple[int, int]:
    """Atom span of an event ((start, end) inclusive)."""
    if isinstance(event, _NumEvent):
        return event.atom_start, event.atom_end
    return event.atom_index, event.atom_index


def _events_between(events: list[_Event], atom_end: int, atom_start: int) -> bool:
    """True when any event lies strictly inside (``atom_end``, ``atom_start``)."""
    return any(atom_end < _event_span(e)[0] and _event_span(e)[1] < atom_start for e in events)


def _fraction_is_single_digit_word(atoms: list[str], operand: _Operand) -> bool:
    """True when the fractional operand's span holds at most ONE whole
    number-word atom.

    ``_dedup_numbers`` merges a duplicated digit BEFORE point composition,
    so "twenty point five five" reaches here as one 5-valued operand
    spanning both "five" atoms — indistinguishable by value from the split
    form "f ive". The atoms tell them apart: a split form's fragments are
    not number words individually, while a duplicated (or multi-digit
    fractional, "point five five" = .55) span holds two whole number-word
    atoms — ambiguous, so the caller abstains (found by codex-review: the
    duplicated form composed .5 and confidently answered 21.50).
    """
    whole_words = sum(
        1
        for atom in atoms[operand.atom_start : operand.atom_end + 1]
        if _collapse_repeats(atom) in _NUMBER_WORDS
    )
    return whole_words <= 1


def _apply_points(
    operands: list[_Operand], events: list[_Event], atoms: list[str]
) -> list[_Operand]:
    """Compose ``<integer> point <unit digit>`` pairs into decimal operands.

    Round 8: "gains five point five" used to read as a bare 5 (the two
    fives even deduped into one across the event-less "point"). A point
    strictly between two operands — nothing else in the gap, both sides
    adjacent, fractional side a bare unit digit — composes a decimal. A
    point that sits NEXT to an operand but cannot compose is an unmodeled
    decimal (its digit was likely mangled away): abstain, never guess. A
    point far from every operand is scene prose and is ignored.
    """
    points = [e for e in events if isinstance(e, _PointEvent)]
    if not points:
        return operands
    merged = list(operands)
    for point in points:
        composed = False
        for i in range(len(merged) - 1):
            left, right = merged[i], merged[i + 1]
            if not (left.atom_end < point.atom_index < right.atom_start):
                continue
            if (
                point.atom_index - left.atom_end <= _POSTFIX_ADJACENCY
                and right.atom_start - point.atom_index <= _POSTFIX_ADJACENCY
                and not _events_between(
                    [e for e in events if e is not point], left.atom_end, right.atom_start
                )
                and isinstance(left.value, int)
                and isinstance(right.value, int)
                and 0 <= right.value <= 9
                and _fraction_is_single_digit_word(atoms, right)
            ):
                merged[i] = _Operand(
                    Decimal(left.value) + Decimal(right.value) / 10,
                    left.atom_start,
                    right.atom_end,
                )
                del merged[i + 1]
                composed = True
            break
        if composed:
            continue
        near_operand = any(
            min(abs(point.atom_index - o.atom_end), abs(o.atom_start - point.atom_index))
            <= _POSTFIX_ADJACENCY
            for o in merged
        )
        if near_operand:
            raise _Abstain
    return merged


# Copula directly before a restated operand ("speed IS twenty three"): the
# restatement collapse requires it, so two genuinely distinct equal
# quantities in scene prose ("one claw exerts twenty three ... the other
# claw exerts twenty three") never merge (found by python-reviewer: an
# unconditional event-free-gap collapse could turn a would-be abstain into
# a computed answer for coincidental equal values).
_RESTATEMENT_COPULA = "is"


def _dedup_operands(
    operands: list[_Operand], events: list[_Event], atoms: list[str]
) -> list[_Operand]:
    """Collapse a restated equal-value operand whose gap holds no event.

    Round 8: the operand-level extension of ``_dedup_numbers``. The
    obfuscator restates a compound quantity in prose ("swims at twenty
    three ... um speed is twenty three, and speeds up by seven"), which
    ``_dedup_numbers`` cannot see (the raw events alternate 20/3). Two
    guards keep real pairs apart: the gap must be completely event-free
    (an operation, "and", cue, marker or point between equal values keeps
    both — "sixteen ... adds sixteen" stays a real pair), and the second
    occurrence must be introduced by the restatement copula ("... IS
    twenty three"), which scene prose for a distinct second quantity
    ("the other claw exerts twenty three") does not use.
    """
    deduped = [operands[0]] if operands else []
    for operand in operands[1:]:
        previous = deduped[-1]
        restated = (
            operand.atom_start > 0
            and _collapse_repeats(atoms[operand.atom_start - 1]) == _RESTATEMENT_COPULA
        )
        if (
            restated
            and operand.value == previous.value
            and not _events_between(events, previous.atom_end, operand.atom_start)
        ):
            deduped[-1] = previous._replace(atom_end=operand.atom_end)
            continue
        deduped.append(operand)
    return deduped


class _TailSignals(NamedTuple):
    """What follows the last operand, as both resolution branches read it.

    The explicit-chain branch and the implicit two-operand branch each used to
    re-derive these from the raw event lists, and the two derivations drifted
    twice: the non-adjacent-marker noise rule was implemented in one branch
    only (found by codex-review) and so was the subtract-vs-"combined"
    contradiction guard (found by python-reviewer). Both were real
    server-rejected answers. Deriving once and handing the result to both
    branches is what makes a third such divergence impossible rather than
    merely unlikely.
    """

    word_ops: tuple[_OpEvent, ...]
    marks: tuple[_MulMarkerEvent, ...]
    cues: tuple[_CueEvent, ...]
    last_atom_end: int

    def is_adjacent(self, atom_index: int) -> bool:
        """Whether a trailing token sits close enough to modify the operand.

        Distance is the whole distinction between an operator and scene noise:
        "...factors what is total force?" is an implicit add, while an adjacent
        marker multiplies.
        """
        return atom_index - self.last_atom_end <= _POSTFIX_ADJACENCY

    @property
    def mult_ops(self) -> list[_OpEvent]:
        return [op for op in self.word_ops if op.op == _MUL]

    @property
    def sub_ops(self) -> list[_OpEvent]:
        return [op for op in self.word_ops if op.op == _SUB]

    @property
    def other_ops(self) -> list[_OpEvent]:
        return [op for op in self.word_ops if op.op not in (_MUL, _SUB)]

    @property
    def adjacent_marks(self) -> list[_MulMarkerEvent]:
        """Trailing multiplicative markers close enough to count as evidence."""
        return [m for m in self.marks if self.is_adjacent(m.atom_index)]

    @property
    def contradicts_subtraction(self) -> bool:
        """A trailing additive cue against a subtract reading.

        Every corpus-accepted additive cue is additive and the subtract
        reading was server-rejected, so this abstains rather than guessing —
        in both branches, which is the point.

        Round 9: this read ``c.word == "combined"`` — one member of
        ``_ADDITIVE_CUES`` standing in for the set. A challenge cued with
        "total" walked straight past the guard and submitted the subtract
        reading, which the server rejected. Deriving the signal once was
        never the same thing as lexicalising it once.
        """
        return any(c.word in _ADDITIVE_CUES for c in self.cues)


class _Decision(NamedTuple):
    """A rule's verdict, with ``stop`` carrying the whole point of the type.

    A rule that abstains and a rule that does not apply both look like
    ``None`` downstream, and a plain ``... -> str | None`` table cannot tell
    them apart: the abstaining rule would fall through to later rules and
    answer where the grammar says stay silent. Nine amendments' worth of
    guards are abstains, so that collapse would not be a subtle regression —
    it would be most of them.
    """

    stop: bool
    answer: str | None


_ABSTAIN = _Decision(stop=True, answer=None)
"""The rule fires and the parser stays silent."""


def _answer(value: str | None) -> _Decision:
    """The rule fires with a computed answer — ``None`` included.

    ``_compute_chain`` returns ``None`` for an out-of-domain step (negative
    intermediate, division by zero). That is a fired rule producing no
    answer, not a rule declining to apply, so it must stop too.
    """
    return _Decision(stop=True, answer=value)


_Ctx = TypeVar("_Ctx")


@dataclass(frozen=True)
class _Rule(Generic[_Ctx]):
    """One grammar rule: when it applies, and what it decides.

    ``when`` and ``then`` stay separate so the table reads as a column of
    conditions — that column is the answer to "which row does my next
    amendment go in, and where".
    """

    name: str
    when: Callable[[_Ctx], bool]
    then: Callable[[_Ctx], _Decision]


def _resolve_operation(rules: tuple[_Rule[_Ctx], ...], ctx: _Ctx) -> str | None:
    """Walk an ordered rule table and return the first firing rule's answer.

    Order is the grammar: earlier rows are the more specific readings. Every
    table ends in an unconditional terminal row, so falling off the end is a
    table-authoring bug, never a parse outcome.
    """
    for rule in rules:
        if rule.when(ctx):
            decision = rule.then(ctx)
            if decision.stop:
                return decision.answer
    raise AssertionError("rule table is not total — it must end in a terminal row")


class _Positions(NamedTuple):
    """Where every event sits relative to the operands, once and for all."""

    filled: list[set[str]]
    """Per-gap operation sets, guaranteed unambiguous (one op per gap).

    A change-verb is collapsed to plain add only in a gap that also holds an
    explicit add; a lone ``_ADD_CHANGE`` survives here on purpose, because the
    tail rules key on it (``_ExplicitCtx.mul_override`` tests
    ``chain == [_ADD_CHANGE]``). Normalisation happens at compute time.
    """
    tail: _TailSignals
    ands: list[_AndEvent]


def _gap_index(operands: list[_Operand], atom_index: int) -> int | None:
    """Which operand gap an atom index falls into, or ``None`` if it falls in none.

    ``None`` means the index sits inside an operand's own atom range. What that
    means is the caller's business, and the two callers disagree: for an
    operation it is impossible by construction and abstains, for a marker it is
    a position the grammar simply does not read.
    """
    for gap, (left, right) in enumerate(zip(operands, operands[1:], strict=False)):
        if left.atom_end < atom_index < right.atom_start:
            return gap
    return None


def _same_time_unit(text_between: str, text_after: str) -> bool:
    """Whether the rate and the duration name the same time unit, and no other.

    Any unit word in between counts, so "per velocity SECOND for two minutes"
    disagrees. A rate that names no unit is per second.
    """
    rates = {match[1][:3] for match in _RATE_UNIT_RE.finditer(text_between)}
    if _RATE_WITHOUT_UNIT in rates:
        rates = rates - {_RATE_WITHOUT_UNIT} | {_DEFAULT_RATE_UNIT}
    rates |= {unit[:3] for unit in _TIME_UNITS if unit in text_between}
    units = {unit[:3] for unit in _TIME_UNITS if text_after.startswith(unit)}
    return bool(units) and rates == units


def _is_one_number(operand: _Operand, atoms: list[str]) -> bool:
    """Whether the operand's atoms spell one number, not two equal ones merged."""
    spelled = _collapse_repeats("".join(atoms[operand.atom_start : operand.atom_end + 1]))
    return len(spelled) <= _LONGEST_PLAIN_NUMBER and _REPEATED_NUMBER_RE.search(spelled) is None


def _restates_the_rate(left: _Operand, right: _Operand, atoms: list[str]) -> bool:
    """Whether ``left`` is a bare repeat, not a time or a length of its own."""
    text = _collapse_repeats("".join(atoms[left.atom_end + 1 : right.atom_start]))
    return not text.startswith(_TIME_UNITS) and (
        _LENGTH_UNIT_RE.search(text) is None or _RATE_PER_RE.match(text) is not None
    )


def _distance_travelled(
    operands: list[_Operand], events: list[_Event], atoms: list[str]
) -> str | None:
    """Rate times time for "swims at R meters per second for T seconds, how far?".

    Round 10. All four parts must be there: the question "how far", a "per"
    after the rate, a time unit directly after the last operand, and nothing
    but the rate before it. The obfuscator restates the rate ("at FOUR meters
    per second and swams FOUR for six seconds"), so every operand ahead of the
    time must be that same value; a product symbol in a gap agrees with the
    reading and any other operation breaks it. A restatement repeats a rate:
    the FIRST number carries the "per" and no later one is a time or a length
    of its own. Equal numbers merged before this point ("swims five meters,
    then at five meters per second") are not one quantity and abstain. Both
    time units must be the same: "per second for two minutes" needs a
    conversion this grammar lacks.
    """
    rate, duration = operands[0], operands[-1]
    after_rate = _collapse_repeats("".join(atoms[rate.atom_end + 1 : operands[1].atom_start]))
    text_after = _collapse_repeats("".join(atoms[duration.atom_end + 1 :]))
    text_between = _collapse_repeats("".join(atoms[rate.atom_end + 1 : duration.atom_start]))
    if not (
        _DURATION_THEN_HOW_FAR_RE.match(text_after)
        and not any(stem in text_between for stem in _PAUSE_STEMS)
        and all(_is_one_number(operand, atoms) for operand in operands)
        and _RATE_PER_RE.match(after_rate)
        and _same_time_unit(text_between, text_after)
        and all(operand.value == rate.value for operand in operands[:-1])
        and all(
            _restates_the_rate(left, right, atoms)
            for left, right in zip(operands[1:], operands[2:], strict=False)
        )
    ):
        return None
    spelled = _collapse_repeats("".join(atoms[duration.atom_start : duration.atom_end + 1]))
    if spelled.startswith("for") and spelled not in _NUMBER_WORDS | _COMPOUND_WORDS:
        # The preposition was merged into the number: "for ten" is one edit
        # from fourteen, "for tw(enty)" one from forty.
        return None
    between = [
        e
        for e in events
        if rate.atom_end < _event_span(e)[0] and _event_span(e)[1] < duration.atom_start
    ]
    if any(isinstance(e, _OpEvent) and e.op != _MUL for e in between):
        return None
    return _compute_chain([rate, duration], [_MUL])


def _place_gap_ops(
    operands: list[_Operand], ops: list[_OpEvent]
) -> tuple[list[list[str]], list[_OpEvent]] | None:
    """Bucket operation events by position into per-gap lists and a tail list.

    Head/tail symbols are noise; a head word-operation is question framing
    ("how many more ...") and poisons the read. ``None`` is the abstain, for
    that head word-op and for an op inside an operand's own atom range.
    """
    last = operands[-1]
    gap_ops: list[list[str]] = [[] for _ in range(len(operands) - 1)]
    tail_word_ops: list[_OpEvent] = []
    for op in ops:
        if op.atom_index < operands[0].atom_start:
            if not op.is_symbol:
                return None
            continue
        if op.atom_index > last.atom_end:
            if not op.is_symbol:
                tail_word_ops.append(op)
            continue
        gap = _gap_index(operands, op.atom_index)
        if gap is None:
            # Inside an operand's own atom range — impossible by construction.
            return None
        gap_ops[gap].append(op.op)
    return gap_ops, tail_word_ops


def _place_marks(
    operands: list[_Operand], marks: list[_MulMarkerEvent], gap_ops: list[list[str]]
) -> list[_MulMarkerEvent] | None:
    """Fold multiplicative markers into ``gap_ops`` in place; return the tail ones.

    A marker between two operands makes that gap a product ("the force is
    doubled by two"), beating a generic change-verb in the same gap
    ("increases ... by a factor seven"); any other op word alongside a marker
    is a real conflict and abstains through the caller's ``len(f) > 1`` check.
    A marker BEFORE the first operand poisons the read like a head op word does
    (zero corpus occurrences — an unmodeled phrasing, so abstain rather than
    let the additive path silently override a multiplicative cue): that is the
    ``None``. Markers after the last operand feed the tail rules; a
    non-adjacent trailing marker is scene noise ("...physicx factors").

    Runs AFTER ``_place_gap_ops`` and reads what it wrote — the override is
    defined against the ops already placed, so the order is load-bearing.
    """
    last = operands[-1]
    tail_marks: list[_MulMarkerEvent] = []
    for mark in marks:
        if mark.atom_index < operands[0].atom_start:
            return None
        if mark.atom_index > last.atom_end:
            tail_marks.append(mark)
            continue
        gap = _gap_index(operands, mark.atom_index)
        if gap is None:
            continue
        if not gap_ops[gap] or set(gap_ops[gap]) == {_ADD_CHANGE}:
            gap_ops[gap] = [_MUL]
        else:
            gap_ops[gap].append(_MUL)
    return tail_marks


def _removed_outright(atoms: list[str], operand: _Operand) -> bool:
    """Whether a removal verb and "away" stand directly before ``operand``.

    Only this pair outranks a "total" cue; every other subtraction against an
    additive cue still abstains. A split "awa y" leaves its last letter to the
    number ("y four"), so the operand's first atom is tried as well.
    """
    start = operand.atom_start
    ends = (start, start + 1) if operand.atom_end > start else (start,)
    removals = tuple(verb + _REMOVAL_ADVERB for verb in _REMOVAL_VERBS)
    return any(
        _collapse_repeats("".join(atoms[max(0, start - 6) : end])).endswith(removals)
        for end in ends
    )


def _asks_for_force_times(atoms: list[str], atom_end: int) -> bool:
    """Whether the tail spells ``force*<quantity>`` ("force*distance")."""
    for index in range(atom_end + 1, len(atoms) - 1):
        if atoms[index] == "*" and _collapse_repeats(atoms[index - 1]) == "force":
            factor = _collapse_repeats("".join(atoms[index + 1 : index + 4]))
            return factor.startswith(_FORCE_FACTORS)
    return False


def _apply_gap_phrases(
    filled: list[set[str]], operands: list[_Operand], atoms: list[str]
) -> list[set[str]]:
    """Operations carried by a phrase around a two-operand gap, not by a verb.

    Round 10. "a mass of three KILOGRAMS accelerates at two" is Newton's
    product (the sum was rejected all three times it was submitted); "the
    other claw GRABS AWAY twenty two" takes the second quantity off the first;
    a question that spells the formula ("total FORCE*NEURONS") asks for the
    product whatever verb sat in the gap.
    """
    if len(operands) != 2:
        return filled
    first, second = operands
    in_gap = _collapse_repeats("".join(atoms[first.atom_end + 1 : second.atom_start]))
    tail = _collapse_repeats("".join(atoms[second.atom_end + 1 :]))
    if (
        filled[0] == {_ADD_CHANGE}
        and in_gap.startswith(_MASS_UNIT)
        and _ACCELERATION_RE.search(in_gap)
        and _METERS_PER_RE.match(tail)
        and "force" in tail
    ):
        return [{_MUL}]
    if _SUB not in filled[0] and _asks_for_force_times(atoms, second.atom_end):
        return [{_MUL}]
    if not filled[0] and _removed_outright(atoms, second):
        return [{_SUB}]
    return filled


def _drop_distributive_head(
    operands: list[_Operand], events: list[_Event], atoms: list[str]
) -> list[_Event]:
    """Drop a leading "each" when the last operand counts the bodies.

    Round 10. "EACH lobster has thirty two nootons and TWO LOBSTERS push
    together" is the count-noun product; the head marker agrees with it. A
    head marker without that count still abstains in ``_place_marks``.
    """
    if not _counts_bodies(atoms, operands[-1], operands[0]):
        return events
    return [
        e
        for e in events
        if not (
            isinstance(e, _MulMarkerEvent)
            and e.atom_index < operands[0].atom_start
            and _collapse_repeats(atoms[e.atom_index]) == "each"
        )
    ]


def _classify_positions(operands: list[_Operand], events: list[_Event]) -> _Positions | None:
    """Fold the event stream into per-gap and tail buckets, or abstain.

    Deliberately NOT part of the rule tables below. This is a fold, not a
    decision cascade: the four abstains here are guard clauses of the
    classification itself, and they cannot be written as predicates over a
    context because the context is precisely what this loop is building.
    Rules decide what the arrangement MEANS; this decides what the
    arrangement IS.

    The two positional passes were lifted into ``_place_gap_ops`` and
    ``_place_marks`` for the C901 budget (2026-08-31), unchanged and in the
    same order. Nothing about the tail signals is derived twice — that split
    is the one ADR-0062's 10th amendment forbids, and it is not this one.
    """
    ops = [e for e in events if isinstance(e, _OpEvent)]
    ands = [e for e in events if isinstance(e, _AndEvent)]
    cues = [e for e in events if isinstance(e, _CueEvent)]
    marks = [e for e in events if isinstance(e, _MulMarkerEvent)]
    last = operands[-1]

    placed = _place_gap_ops(operands, ops)
    if placed is None:
        return None
    gap_ops, tail_word_ops = placed

    tail_marks = _place_marks(operands, marks, gap_ops)
    if tail_marks is None:
        return None

    # A change-verb alongside a plain add in the same gap ("...collide and+
    # increases by seven") is agreement, not conflict: both mean add, and
    # the explicit "+" removes the change-verb's marker-override
    # eligibility. Collapse before the ambiguity check.
    filled = [
        {_normalize_op(op) for op in g} if set(g) >= {_ADD, _ADD_CHANGE} else set(g)
        for g in gap_ops
    ]
    if any(len(f) > 1 for f in filled):
        return None

    return _Positions(
        filled=filled,
        tail=_TailSignals(
            word_ops=tuple(tail_word_ops),
            marks=tuple(tail_marks),
            cues=tuple(c for c in cues if c.atom_index > last.atom_end),
            last_atom_end=last.atom_end,
        ),
        ands=ands,
    )


@dataclass(frozen=True)
class _ExplicitCtx:
    """Everything the explicit-chain tail rules read, derived once."""

    operands: list[_Operand]
    chain: list[str]
    tail: _TailSignals
    contradicting: list[_OpEvent]
    """Tail operations that do not restate the chain's last step."""
    mul_override: bool
    """Whether those contradicting tail ops are the one attested exception."""
    and_inside_chain: bool
    """Whether a clause-joining "and" sits in one of the operand gaps."""
    removed_outright: bool
    """Whether "grabs away" directly before the last operand settles the subtraction."""
    question: str
    """Everything after the last operand, collapsed and joined."""
    operand_restated: bool
    """Whether a chain of three or more says one of its quantities twice."""
    mul_symbol_in_unit_phrase: bool
    """Whether a gap's lone "*" sits between a number and its own unit noun."""


def _unit_phrase_variants(atoms: list[str], start: int, stop: int, claimed: set[int]) -> list[str]:
    """Collapsed merges of the first few unclaimed atoms from ``start``.

    Word splitting is a first-class obfuscation layer, and it is applied per
    occurrence: the same noun arrives as "newtons" in one place and "new
    tons" in another. Comparing single atoms therefore misses the repetition
    that the unit-phrase guard is built on (found by codex-review). Merging
    is bounded and stops at the first atom already claimed by a lexeme, so a
    cue or operand can never be swallowed into a "unit noun".
    """
    variants: list[str] = []
    merged = ""
    for index in range(start, min(stop, start + _MAX_UNIT_PHRASE_ATOMS)):
        if index in claimed:
            break
        merged += atoms[index]
        variants.append(_collapse_repeats(merged))
    return variants


def _same_unit_noun(left: list[str], right: list[str]) -> bool:
    """Whether two unit phrases are the same noun under the obfuscator."""
    return any(
        a == b or (len(a) >= _FUZZY_MIN_TOKEN and _within_one_edit(a, b))
        for a in left
        for b in right
    )


def _mul_symbol_inside_unit_phrase(
    atoms: list[str], operands: list[_Operand], events: list[_Event]
) -> bool:
    """Whether a "*" separates an operand from the unit noun both operands share.

    Round 9. ``*`` is a real multiply symbol, but the obfuscator also drops
    it inside a quantity's own unit phrase: "thirty two * newtons and another
    sixteen newtons ... total?" is an addition wearing a product's punctuation,
    and reading the symbol as the operation submitted 512.00 for a 48.00
    question. The tell is positional, not lexical — the atom after the symbol
    is the same unit noun that follows the right operand, so the symbol sits
    between a number and its unit rather than between two quantities. In every
    corpus-accepted ``*``-with-"and" challenge the symbol follows the unit noun
    instead.

    Restricted to ``*`` on purpose: the corpus has one attested ``+`` inside a
    unit phrase where the additive and implicit-add readings coincide and the
    answer was accepted. A stray ``*`` inverts the answer; a stray ``+`` cannot.
    """
    ops = [e for e in events if isinstance(e, _OpEvent)]
    claimed = _event_atoms(events)
    for left, right in zip(operands, operands[1:], strict=False):
        gap = [op for op in ops if left.atom_end < op.atom_index < right.atom_start]
        if len(gap) != 1:
            continue
        symbol = gap[0]
        if not symbol.is_symbol or symbol.op != _MUL:
            continue
        after_symbol = _unit_phrase_variants(
            atoms, symbol.atom_index + 1, right.atom_start, claimed
        )
        after_right = _unit_phrase_variants(atoms, right.atom_end + 1, len(atoms), claimed)
        if _same_unit_noun(after_symbol, after_right):
            return True
    return False


def _and_inside_chain(operands: list[_Operand], ands: list[_AndEvent]) -> bool:
    """Whether an "and" falls strictly between two consecutive operands."""
    return any(
        left.atom_end < a.atom_index < right.atom_start
        for a in ands
        for left, right in zip(operands, operands[1:], strict=False)
    )


def _has_unit(atoms: list[str], operand: _Operand) -> bool:
    """Whether a unit noun follows ``operand``, whole or split in two."""
    following = _collapse_repeats("".join(atoms[operand.atom_end + 1 : operand.atom_end + 3]))
    return any(tail in following for tail in _UNIT_TAILS)


def _chain_restates_an_operand(operands: list[_Operand], atoms: list[str]) -> bool:
    """Whether a chain of three or more says one quantity twice.

    Either the first quantity comes back inside a later step, or a step is
    said once without its unit and again with it ("+ five water pressure adds
    five nootons").
    """
    if len(operands) < 3:
        return False
    if any(operand.value == operands[0].value for operand in operands[1:]):
        return True

    return any(
        left.value == right.value and _has_unit(atoms, right) and not _has_unit(atoms, left)
        for left, right in zip(operands, operands[1:], strict=False)
    )


def _explicit_context(
    operands: list[_Operand],
    chain: list[str],
    tail: _TailSignals,
    ands: list[_AndEvent],
    events: list[_Event],
    atoms: list[str],
) -> _ExplicitCtx:
    contradicting = [op for op in tail.word_ops if _normalize_op(op.op) != _normalize_op(chain[-1])]
    return _ExplicitCtx(
        operands=operands,
        chain=chain,
        tail=tail,
        contradicting=contradicting,
        mul_override=(
            chain == [_ADD_CHANGE]
            and bool(contradicting)
            and all(op.op == _MUL for op in contradicting)
            and any(tail.is_adjacent(op.atom_index) for op in contradicting)
        ),
        and_inside_chain=_and_inside_chain(operands, ands),
        removed_outright=_removed_outright(atoms, operands[-1]),
        question=_collapse_repeats("".join(atoms[operands[-1].atom_end + 1 :])),
        operand_restated=_chain_restates_an_operand(operands, atoms),
        mul_symbol_in_unit_phrase=_mul_symbol_inside_unit_phrase(atoms, operands, events),
    )


# Ordered grammar for a fully specified chain — every gap carries one agreed
# operation, and what follows the last operand must be consistent with it.
_EXPLICIT_TAIL_RULES: tuple[_Rule[_ExplicitCtx], ...] = (
    # Tail operations must restate the last step ("gains eight more") or be a
    # multiplicative/divisive contradiction — then abstain. One exception
    # (round 7, twin-confirmed): an ADJACENT multiplicative tail after a
    # single change-verb gap ("increases it by three times") overrides the
    # change-verb to multiply.
    #
    # In the cascade this rewrote the chain to [_MUL] and fell into the
    # subtract-vs-"combined" guard below; _normalize_op(_MUL) is never _SUB,
    # so that guard was inert after an override and answering here is exactly
    # equivalent. This is the one place the table short-circuits a
    # fall-through rather than transcribing it — the differential replay is
    # what proves it.
    _Rule(
        "adjacent_multiplicative_tail_overrides_change_verb",
        # mul_override already requires a non-empty ``contradicting``.
        lambda c: c.mul_override,
        lambda c: _answer(_compute_chain(c.operands, [_MUL])),
    ),
    # Round 9. A chain longer than two operands whose gaps are broken by an
    # "and" is two statements glued into one fold, not one arithmetic
    # sentence: "swims at twenty three cm ... AND its claws exert ... the
    # product twenty three * seven" folded the scene speed into the product
    # and submitted 3703.00. This docstring's own grammar — operands and
    # operations interleave STRICTLY — is what an intervening clause boundary
    # breaks. The corpus's only correct three-operand chain has no "and" in
    # any gap; both server-rejected ones do.
    _Rule(
        "long_chain_broken_by_a_connective",
        lambda c: len(c.operands) > 2 and c.and_inside_chain,
        lambda _c: _ABSTAIN,
    ),
    # Round 10. "swims at twenty three ... increases by twenty three plus four"
    # restates the first quantity inside the step, so folding every number
    # counts it twice. All four submitted folds of this shape were rejected.
    # Two equal steps that each carry their own wording ("forty plus seven
    # newtons, it increases by seven") keep their fold, as round 9's tests pin.
    # The other long chain the corpus submitted, a "**" folded into a
    # subtraction, was rejected too: a product inside a longer chain has more
    # than one order to fold in.
    _Rule(
        "long_chain_restates_an_operand_or_mixes_a_product",
        lambda c: (
            c.operand_restated
            or (len(c.operands) > 2 and _MUL in c.chain and set(c.chain) != {_MUL})
        ),
        lambda _c: _ABSTAIN,
    ),
    # Round 9. See _mul_symbol_inside_unit_phrase: the gap's lone "*" is
    # punctuation inside a quantity's unit phrase, not the operation between
    # two quantities. Two readings are attested for the shape, so abstain.
    _Rule(
        "multiplicative_symbol_inside_a_unit_phrase",
        lambda c: c.mul_symbol_in_unit_phrase,
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "tail_operation_contradicts_the_chain",
        lambda c: bool(c.contradicting),
        lambda _c: _ABSTAIN,
    ),
    # A subtraction chain against a trailing additive cue ("another lobster
    # slows by fifteen ... what's the combined velocity?") is contradictory:
    # every corpus-accepted additive cue is additive, and the subtract reading
    # was server-rejected — abstain, never guess. Round 9 widened the cue from
    # the single word "combined" to all of _ADDITIVE_CUES; a "total"-cued
    # challenge had been walking past this row.
    _Rule(
        "subtraction_chain_against_additive_cue",
        lambda c: (
            any(_normalize_op(op) == _SUB for op in c.chain)
            and (c.tail.contradicts_subtraction or "together" in c.question)
            and not c.removed_outright
        ),
        lambda _c: _ABSTAIN,
    ),
    # Round 10. The question names a quantity a sum is not: an impulse, or a
    # "force mass ratio".
    _Rule(
        "additive_chain_against_a_product_question",
        lambda c: (
            all(_normalize_op(op) == _ADD for op in c.chain)
            and ("impulse" in c.question or "masratio" in c.question)
        ),
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "explicit_chain",
        lambda _c: True,
        lambda c: _answer(_compute_chain(c.operands, [_normalize_op(op) for op in c.chain])),
    ),
)


def _swallowed_a_preposition(operand: _Operand, atoms: list[str]) -> bool:
    """Whether the operand reads "for" plus a smaller number as one number word.

    "for ten" is one edit from fourteen and "for tw(enty)" one from forty, so
    the merge passes the lexicon. The atoms tell them apart: here a fragment
    ends right after "for" and the rest opens a number of its own, while
    "for ty", "for teen" and "foo rteen" spell forty and fourteen. Before a
    time unit "for" is expected, so there "teen" may be a doubled "ten" too.
    """
    span = atoms[operand.atom_start : operand.atom_end + 1]
    cut = next(
        (n for n in range(1, len(span)) if _collapse_repeats("".join(span[:n])) == "for"), None
    )
    raw = "".join(span)
    times = _collapse_repeats("".join(atoms[operand.atom_end + 1 : operand.atom_end + 5]))
    if times.startswith(_TIME_UNITS) and _collapse_repeats(raw) == "forten":
        return cut is not None or _FOURTEEN_WITHOUT_U_RE.fullmatch(raw) is None
    if cut is None:
        return False
    rest = "".join(span[cut:])
    return (
        _NUMBER_AFTER_FOR_RE.match(_collapse_repeats(rest)) is not None
        and _TEEN_RE.fullmatch(rest) is None
    )


def _resolve(operands: list[_Operand], events: list[_Event], atoms: list[str]) -> str | None:
    """Fit ops/cues around the operands and compute, or abstain.

    Grammar: operands and explicit operations must interleave strictly —
    every gap between consecutive operands carries exactly one agreed
    operation, and anything after the last operand must be consistent with
    it. A two-operand challenge with an empty gap may still resolve through
    the guarded implicit rules (question-tail add/multiply, adjacent postfix
    operator).
    """
    if len(operands) < 2:
        return None

    if any(_swallowed_a_preposition(operand, atoms) for operand in operands):
        return None

    distance = _distance_travelled(operands, events, atoms)
    if distance is not None:
        return distance

    events = _drop_distributive_head(operands, events, atoms)
    positions = _classify_positions(operands, events)
    if positions is None:
        return None
    filled, tail, ands = positions.filled, positions.tail, positions.ands
    filled = _apply_gap_phrases(filled, operands, atoms)

    if all(filled):
        return _resolve_operation(
            _EXPLICIT_TAIL_RULES,
            _explicit_context(operands, [next(iter(f)) for f in filled], tail, ands, events, atoms),
        )

    if len(operands) != 2 or any(filled):
        # Chains (3+) never resolve implicitly; a half-filled two-operand
        # read is contradictory.
        return None
    return _resolve_implicit(operands, tail, ands, atoms)


@dataclass(frozen=True)
class _ImplicitCtx:
    """Everything the implicit two-operand rules read, derived once.

    The nested conditions of the old cascade become named fields here, and
    each flattened rule re-states the field it sits under. That is what keeps
    an inner abstain from leaking into a later branch when the nesting goes
    away.
    """

    operands: list[_Operand]
    tail: _TailSignals
    and_between: bool
    cue_after: bool
    sub_tail: list[_OpEvent]
    other_tail: list[_OpEvent]
    has_mult_signal: bool
    mult_adjacent: bool
    sub_all_adjacent: bool
    imperative_add: bool
    count_noun_after: bool
    event_count: bool
    """Whether the second operand counts strikes ("it strikes four")."""
    unit_first: str | None
    unit_second: str | None
    possessed_bare_count: bool
    explicit_add: bool
    like_units: bool


def _implicit_context(
    operands: list[_Operand],
    tail: _TailSignals,
    ands: list[_AndEvent],
    atoms: list[str],
) -> _ImplicitCtx:
    """Derive the implicit-rule facts eagerly.

    Every helper involved is pure and cannot raise ``_Abstain`` (the raises
    all sit upstream, in operand building), and each lookback is bounded, so
    computing them all up front is observationally identical to the lazy
    cascade this replaces.
    """
    first, second = operands
    mult_tail = tail.mult_ops
    other_tail = tail.other_ops

    # A trailing multiplicative marker counts as evidence only when adjacent —
    # unlike a trailing multiplicative VERB, whose non-adjacent "what is the
    # product?" question form is corpus-attested. A between-operand marker was
    # already folded into the gap by _classify_positions and never reaches here.
    adjacent_marks = tail.adjacent_marks

    unit_first = _adjacent_atom(atoms, first.atom_end)
    unit_second = _adjacent_atom(atoms, second.atom_end)
    # Fuzzy unit pairing needs the same length floor as every other fuzzy
    # comparison in this module: two short noise fragments ("me"/"ne") sit
    # one edit apart far too easily. Exact equality has no floor (the corpus
    # abbreviates units down to "cm", and equal short units are real signal).
    like_units = unit_first is not None and (
        unit_first == unit_second
        or (
            unit_second is not None
            and len(unit_first) >= _FUZZY_MIN_TOKEN
            and len(unit_second) >= _FUZZY_MIN_TOKEN
            and _within_one_edit(unit_first, unit_second)
        )
        # Round 10: the obfuscator cut the noun in one place only ("neu tons"
        # beside "neutons").
        or _split_atom_after(atoms, first.atom_end) == unit_second
        or unit_first == _split_atom_after(atoms, second.atom_end)
    )

    # A bare trailing additive verb ("... how many more?") is question
    # framing, not an operator — except the imperative "please add them",
    # an explicit instruction which resolves the add below.
    imperative_add = bool(other_tail) and all(op.word in _IMPERATIVE_ADD_WORDS for op in other_tail)
    sub_tail = tail.sub_ops

    return _ImplicitCtx(
        operands=operands,
        tail=tail,
        and_between=_and_inside_chain(operands, ands),
        cue_after=bool(tail.cues),
        sub_tail=sub_tail,
        other_tail=other_tail,
        has_mult_signal=bool(mult_tail or adjacent_marks),
        mult_adjacent=bool(adjacent_marks)
        or any(tail.is_adjacent(op.atom_index) for op in mult_tail),
        sub_all_adjacent=all(tail.is_adjacent(op.atom_index) for op in sub_tail),
        imperative_add=imperative_add,
        count_noun_after=_counts_bodies(atoms, second, first),
        event_count=_counts_strikes(atoms, first, second),
        unit_first=unit_first,
        unit_second=unit_second,
        possessed_bare_count=_possessed_bare_count(atoms, second),
        # An explicit arithmetic instruction ("what is the sum of these" /
        # "please add them") waives the like-unit guard: the corpus pairs
        # unlike quantities (velocity + force) under an explicit sum, and the
        # multiplicative reading was server-rejected.
        explicit_add=imperative_add or any(c.word == "sum" for c in tail.cues),
        like_units=like_units,
    )


# Ordered grammar for two operands with no explicit operation between them.
# Priority: a multiplicative signal (specific) beats the additive question
# cue (generic); a postfix subtraction requires immediate adjacency; the
# implicit add requires the connective, the cue, and the unit guard — unless
# an explicit arithmetic instruction ("sum" / "add them") waives it.
#
# Each block below is exhaustive over its own signal, which is what replaces
# the old nesting: nothing falls out of the multiplicative block into the
# subtraction block.
_IMPLICIT_RULES: tuple[_Rule[_ImplicitCtx], ...] = (
    # --- multiplicative signal --------------------------------------------
    _Rule(
        "multiplicative_signal_conflicts_with_subtraction",
        lambda c: c.has_mult_signal and bool(c.sub_tail),
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "multiplicative_signal_supported_by_connective_or_adjacency",
        lambda c: c.has_mult_signal and (c.and_between or c.mult_adjacent),
        lambda c: _answer(_compute_chain(c.operands, [_MUL])),
    ),
    _Rule(
        "multiplicative_signal_unsupported",
        lambda c: c.has_mult_signal,
        lambda _c: _ABSTAIN,
    ),
    # --- postfix subtraction ----------------------------------------------
    _Rule(
        "postfix_subtraction_mixed_with_another_operation",
        lambda c: bool(c.sub_tail) and bool(c.other_tail),
        lambda _c: _ABSTAIN,
    ),
    # A subtraction against a trailing additive cue ("another lobster slows
    # by fifteen ... what's the combined velocity?") is contradictory: every
    # corpus-accepted additive cue is additive, and the subtract reading was
    # server-rejected — abstain, never guess. Round 9 widened the cue from the
    # single word "combined" to all of _ADDITIVE_CUES.
    _Rule(
        "postfix_subtraction_against_additive_cue",
        lambda c: bool(c.sub_tail) and c.tail.contradicts_subtraction,
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "postfix_subtraction_adjacent",
        lambda c: bool(c.sub_tail) and c.sub_all_adjacent,
        lambda c: _answer(_compute_chain(c.operands, [_SUB])),
    ),
    _Rule(
        "postfix_subtraction_not_adjacent",
        lambda c: bool(c.sub_tail),
        lambda _c: _ABSTAIN,
    ),
    # --- additive readings -------------------------------------------------
    _Rule(
        "trailing_additive_verb_is_question_framing",
        lambda c: bool(c.other_tail) and not c.imperative_add,
        lambda _c: _ABSTAIN,
    ),
    # Count multiplier: "twenty five newtons and three claws" — a claw count
    # directly after the second operand multiplies the per-claw magnitude
    # (every corpus-accepted example is a product).
    _Rule(
        "count_noun_after_second_operand_multiplies",
        lambda c: c.and_between and c.cue_after and c.count_noun_after,
        lambda c: _answer(_compute_chain(c.operands, [_MUL])),
    ),
    # Round 10. "it strikes four, how much total force?" counts strikes:
    # every accepted reading, with or without "times", is the product, and the
    # additive reading of the bare form was rejected every time.
    _Rule(
        "counted_strikes_multiply",
        lambda c: c.and_between and c.cue_after and c.event_count,
        lambda c: _answer(_compute_chain(c.operands, [_MUL])),
    ),
    # Implicit add: "X <unit> and Y <unit>, what is the total?"
    _Rule(
        "implicit_add_needs_connective_and_cue",
        lambda c: not (c.and_between and (c.cue_after or c.imperative_add)),
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "implicit_add_needs_a_unit_on_both_operands",
        lambda c: c.unit_first is None or c.unit_second is None,
        lambda _c: _ABSTAIN,
    ),
    # A same-subject bare possessed count ("...and it has twoo, whats total
    # force?") is ambiguous: corpus "has" adds when another entity holds the
    # quantity ("the weaker claw has fourteen") but multiplies when the same
    # subject possesses a count of claws, and here the count noun was mangled
    # away — abstain rather than guess either way. The lookback is merge-aware
    # ("i t ha s two" still reads as "it has"; found by codex-review: a raw
    # single-atom check missed the split form).
    _Rule(
        "same_subject_possessed_bare_count_is_ambiguous",
        lambda c: c.unit_second in _QUESTION_TOKENS and c.possessed_bare_count,
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "implicit_add_needs_like_units_or_an_explicit_instruction",
        lambda c: not (c.like_units or c.unit_second in _QUESTION_TOKENS or c.explicit_add),
        lambda _c: _ABSTAIN,
    ),
    _Rule(
        "implicit_add",
        lambda _c: True,
        lambda c: _answer(_compute_chain(c.operands, [_ADD])),
    ),
)


def _resolve_implicit(
    operands: list[_Operand],
    tail: _TailSignals,
    ands: list[_AndEvent],
    atoms: list[str],
) -> str | None:
    """Resolve two operands with no explicit operation between them."""
    return _resolve_operation(_IMPLICIT_RULES, _implicit_context(operands, tail, ands, atoms))


def _atom_before(atoms: list[str], atom_start: int) -> str | None:
    """Collapsed form of the atom immediately before ``atom_start``, if any."""
    return _collapse_repeats(atoms[atom_start - 1]) if atom_start > 0 else None


def _counts_strikes(atoms: list[str], first: _Operand, second: _Operand) -> bool:
    """True for "it strikes four, how much total force?".

    The question must follow the bare number: "strikes twelve neurons" states
    a force, whatever the unit's spelling. "The right claw strikes twelve" may
    state one too, so a striker named in between does not count; "the second
    claw is repeated three" counts whoever is named.
    """
    verb = _atom_before(atoms, second.atom_start)
    words = [_collapse_repeats(atom) for atom in atoms[first.atom_end + 1 : second.atom_start]]
    in_gap = _collapse_repeats("".join(word for word in words if word not in _FILLER_ATOMS))
    if verb in _STRIKE_VERBS:
        if not _SAME_STRIKER_RE.fullmatch(in_gap) or any(s in in_gap for s in _NEW_STRIKER_STEMS):
            return False
    elif verb != _REPEAT_VERB or "other" in in_gap:
        return False
    rest = [_collapse_repeats(atom) for atom in atoms[second.atom_end + 1 :]]
    text = _collapse_repeats("".join(a for a in rest if a not in _FILLER_ATOMS))
    return text.startswith((*_QUESTION_TOKENS, _STRUCK_THING))


def _counts_bodies(atoms: list[str], operand: _Operand, measured: _Operand) -> bool:
    """True when ``operand`` counts claws or lobsters ("two claws", "ten lobsters").

    "lobsters" arrives in up to three fragments and misspelled by a letter. A
    possessive or compound ("two lobster claws") keeps the singular and does
    not match, except right before a second spelling of the same noun
    ("two lobster lobors"). ``measured`` is the quantity being multiplied, and
    lobsters multiply it only when its own unit says it is a force or a pace:
    "ten crabs and five lobsters" are two counts.
    """
    if _noun_after(atoms, operand.atom_end, _COUNT_NOUN):
        return True
    between = _collapse_repeats("".join(atoms[measured.atom_end + 1 : operand.atom_start]))
    if not _MEASURE_UNIT_RE.match(between):
        return False
    run_up = _collapse_repeats("".join(atoms[max(0, operand.atom_start - 4) : operand.atom_start]))
    if not run_up.endswith(_BODY_COUNT_INTRODUCERS):
        return False
    start = operand.atom_end + 1
    merges = [_collapse_repeats("".join(atoms[start : start + n])) for n in range(1, 5)]
    return any(
        m == _LOBSTERS
        or (m.endswith("s") and _within_one_edit(m, _LOBSTERS))
        or _DOUBLED_LOBSTERS_RE.fullmatch(m) is not None
        for m in merges
    )


def _adjacent_atom(atoms: list[str], atom_end: int) -> str | None:
    """Collapsed form of the atom immediately after ``atom_end``, if any."""
    if atom_end + 1 >= len(atoms):
        return None
    return _collapse_repeats(atoms[atom_end + 1])


def _split_atom_after(atoms: list[str], atom_end: int) -> str | None:
    """Collapsed form of the two atoms after ``atom_end`` joined, if both exist."""
    if atom_end + 2 >= len(atoms):
        return None
    return _collapse_repeats(atoms[atom_end + 1] + atoms[atom_end + 2])


# How many atoms before an operand boundary the possession lookback joins:
# "it has" splits into at most ~4 fragments in the corpus ("i t ha s").
_POSSESSION_LOOKBACK_ATOMS = 4


def _possessed_bare_count(atoms: list[str], operand: _Operand) -> bool:
    """True for the same-subject possession form "it has/uses" directly
    before ``operand``.

    Atom-boundary-free: the fuzzy number merge can absorb a leading fragment
    of the verb into the operand itself ("ha s two" scans as "ha" + a num
    event spanning "s two"), so instead of walking atoms backwards this
    joins the few atoms before EITHER operand boundary and checks the
    collapsed suffix. A false positive here only abstains (coverage loss,
    never a wrong answer).
    """
    for boundary in {operand.atom_start, operand.atom_end}:
        window = "".join(atoms[max(0, boundary - _POSSESSION_LOOKBACK_ATOMS) : boundary])
        if _collapse_repeats(window).endswith(_POSSESSED_COUNT_SUFFIXES):
            return True
    return False


def _noun_after(atoms: list[str], atom_end: int, noun: str) -> bool:
    """True when the atom(s) right after ``atom_end`` spell ``noun``.

    The obfuscator may split the noun across two atoms ("cla ws"), so a
    two-atom merge is also accepted.
    """
    nxt = _adjacent_atom(atoms, atom_end)
    if nxt == noun:
        return True
    if nxt is None or atom_end + 2 >= len(atoms):
        return False
    return _collapse_repeats(atoms[atom_end + 1] + atoms[atom_end + 2]) == noun


def compute_decimal_chain(values: list[Decimal], chain: list[str]) -> str | None:
    """Left-fold *values* under *chain*, abstaining on any out-of-domain step.

    One owner for the CAPTCHA arithmetic domain, shared with the solver's
    EXPR/FINAL cross-check (``verification._compute_decimal_pair``): the
    physical-count domain is non-negative, so a negative intermediate or
    final value, a division by zero, or a non-finite result signals a
    misparse, not a real answer. ``-0.00`` is normalised away — the sign of a
    zero is a formatting artefact and the two readings of one answer must not
    differ by it.
    """
    result = values[0]
    try:
        for op, right in zip(chain, values[1:], strict=False):
            if op == _ADD:
                result += right
            elif op == _SUB:
                result -= right
            elif op == _MUL:
                result *= right
            elif op == _DIV:
                result /= right
            else:
                return None
            if not result.is_finite() or result < 0:
                return None
    except (DivisionByZero, InvalidOperation):
        return None
    formatted = f"{result:.2f}"
    return "0.00" if formatted == "-0.00" else formatted


def _compute_chain(operands: list[_Operand], chain: list[str]) -> str | None:
    """Parsed-operand form of :func:`compute_decimal_chain`."""
    try:
        values = [Decimal(operand.value) for operand in operands]
    except InvalidOperation:
        return None
    return compute_decimal_chain(values, chain)
