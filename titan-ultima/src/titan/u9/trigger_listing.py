"""Ultima IX's triggers in words: a line for each of their commands."""

from __future__ import annotations

__all__ = ["TriggerWords", "trigger_text", "what_it_does"]

from dataclasses import dataclass
from typing import Callable, Optional

from titan.texts import Line, Text
from titan.u9.trigger_operands import BRANCH_COMPARE_OPERATORS, parameter_layout
from titan.u9.triggers import U9Trigger, U9TriggerRecord

_SET, _CHECK, _CHECK_HIGH = 0x0D, 0x0E, 0x5B
_SHOWS = range(0x09, 0x0D)
"""Hides, shows, deletes and makes objects."""
_PLAIN = {"fade", "sound", "placement", "effect_variant"}
"""Values that say nothing when they are 0: there is no effect, or the usual one."""
_MOST = 4


@dataclass(frozen=True)
class TriggerWords:
    """What the numbers in a trigger stand for, ``""`` where that isn't known."""

    kind: Callable[[int], str] = lambda number: ""
    """A type of object."""
    map: Callable[[int], str] = lambda number: ""
    activity: Callable[[int, int], str] = lambda person, number: ""
    """What somebody does: their number and that of the activity."""


def what_it_does(trigger: Optional[U9Trigger]) -> str:
    """``"play speech, show object, and 2 more"``: a trigger in a few words."""
    said = list(
        dict.fromkeys(
            record.semantic_name
            for record in (trigger.records if trigger else ())
            if "branch" not in record.semantic_name
        )
    )
    more = len(said) - _MOST
    return ", ".join(said[:_MOST]) + (f", and {more} more" if more > 0 else "")


def trigger_text(
    trigger: U9Trigger,
    words: TriggerWords = TriggerWords(),
    **details: str | int | float | bool | None,
) -> Text:
    """The commands of *trigger*. Those that go on elsewhere say at which line."""
    marks = {
        record.arg2: at
        for at, record in reversed(list(enumerate(trigger.records)))
        if record.branch is not None and record.branch.form == "label"
    }
    lines = []
    for record in trigger.records:
        branch = record.branch
        goes = branch is not None and branch.form != "label" and not branch.ends_script
        to = marks.get(branch.label) if goes and branch is not None else None
        lines.append(Line(_command(record, words, to), "code", to=to))
    said = {k: v for k, v in details.items() if v is not None and v != ""}
    return Text((tuple(lines),) if lines else (), said)


def _command(record: U9TriggerRecord, words: TriggerWords, to: Optional[int]) -> str:
    branch = record.branch
    if branch is not None and branch.form == "label":
        return f"mark {branch.label}"
    more = [_target(record, words), *_values(record, words), _branch(record, to)]
    said = ", ".join(filter(None, more))
    return f"{record.semantic_name}: {said}" if said else record.semantic_name


def _target(record: U9TriggerRecord, words: TriggerWords) -> str:
    """The objects a command is for."""
    target = record.target_selection
    if target is None:
        return ""
    kind = "" if target.any_type else _named("type", target.target_type, words.kind)
    link = "" if target.link_delta is None else f"link {target.link_delta:+d}"
    return " at ".join(filter(None, (kind, link)))


def _values(record: U9TriggerRecord, words: TriggerWords) -> list[str]:
    stored = record.parameters
    if stored is None:
        return []
    values = stored.as_dict()
    action = record.special_action_info
    if action is not None:
        return [action.meaning]
    if "datum_index" in values:
        value = values["datum_value"] + (8 if record.opcode == _CHECK_HIGH else 0)
        how = "=" if record.opcode == _SET else "<" if values["below"] else ">"
        return [f"flag {values['datum_index']} {how} {value}"]
    if record.activity_reference is not None:
        person, number = record.activity_reference
        name = words.activity(person, number)
        said = [name or f"activity {number} of person {person}"]
        return said + (["alternate routine"] if values["alternate_routine"] else [])
    layout = parameter_layout(record.opcode)
    single = {
        field.name
        for field in (layout[0] if layout else ())
        if field.mask >> field.shift == 1
    }
    said = []
    for name, value in values.items():
        shown = name.replace("_", " ")
        if not value and (
            name in _PLAIN or name == "scale" and record.opcode in _SHOWS
        ):
            continue
        if name == "below":
            said.append("below" if value else "above")
        elif name in single:
            said += [shown] if value else []
        elif name == "map_number":
            said.append(_named("map", value, words.map) if value else "this map")
        elif name == "status_bits":
            said.append(f"{shown} 0x{value:04X}")
        elif name == "minutes":
            said.append(f"{value // 60:02}:{value % 60:02}")
        else:
            said.append(f"{shown} {value}")
    return said


def _branch(record: U9TriggerRecord, to: Optional[int]) -> str:
    branch = record.branch
    if branch is None:
        return ""
    # A command that goes to a mark that isn't there ends the trigger as well.
    goes = "end" if to is None else f"go to mark {branch.label}"
    if branch.form == "jump":
        return goes
    if branch.form == "count_compare":
        how = BRANCH_COMPARE_OPERATORS.get(branch.compare_code or 0)
        if how is None:
            return ""
        return f"{goes} if there are {_COMPARED[how]} {branch.compare_count}"
    return f"{goes} if so"


_COMPARED = {
    "equal": "exactly",
    "not_equal": "not",
    "greater": "more than",
    "less": "fewer than",
    "greater_or_equal": "at least",
    "less_or_equal": "at most",
}


def _named(what: str, number: int, name: Callable[[int], str]) -> str:
    found = name(number).strip()
    return f"{found} ({what} {number})" if found else f"{what} {number}"
