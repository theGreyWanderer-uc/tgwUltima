"""Read titan's own CLI tree so the desktop always matches the installed titan build.

Nothing here hard-codes titan commands: a release build
and the dev build (``titanDev``) can differ, and the UI follows whichever runs.

Typer compatibility: Typer >= 0.29 vendors its own Click and dropped
``Parameter.type``; the type lives on ``parameter.type_descriptor.annotation``.
Only attributes both generations share are read (see titan commit 040904a for
the same feature-detection approach on the execution side).

Command metadata (whether a command prompts, what parameters mean, what a
command produces, what it is about) comes from ``titan._meta.command_metas()``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Subject:
    """What commands are about, in titan's words for every game (``titan._meta.SUBJECTS``)."""

    id: str
    label: str
    section: str  # the label of its section
    term: str  # the game's own word for it ("shapes"), or "" when it's the label


def subjects(cli_group: str) -> list[Subject]:
    """titan's subjects in display order, with *cli_group*'s own words."""
    from titan import _meta

    sections = dict(_meta.SECTIONS)
    return [
        Subject(s.id, s.label, sections[s.section], s.term(cli_group))
        for s in _meta.SUBJECTS
    ]


def subject_label(subject_id: str) -> str:
    from titan._meta import get_subject

    subject = get_subject(subject_id)
    return subject.label if subject else ""


def actions() -> tuple[tuple[str, str], ...]:
    """titan's ``(id, label)`` for what a command does, in display order."""
    from titan._meta import ACTIONS

    return ACTIONS


@dataclass
class Param:
    name: str
    kind: str  # "argument" | "option"
    opts: list[str]
    secondary_opts: list[
        str
    ]  # e.g. "--no-animate" for an "--animate/--no-animate" flag
    required: bool
    is_flag: bool
    type_name: str
    default: str
    help: str
    meaning: str = (
        ""  # titan's parameter kind ("save", "palette", "output-dir", ...), or ""
    )
    choices: list[str] = field(
        default_factory=list
    )  # the values a Choice/Literal option takes
    multiple: bool = False  # repeatable (a list): one option per value


@dataclass
class Command:
    group: str  # titan sub-app ("u7"), or "" for root commands
    name: str
    help: str
    summary: str
    subject: str  # titan's subject id ("sprites")
    action: str  # titan's action id ("export")
    params: list[Param] = field(default_factory=list)
    meta: object | None = field(
        default=None, repr=False, compare=False
    )  # titan CommandMeta

    @property
    def has_game_option(self) -> bool:
        return any("--game" in p.opts for p in self.params)

    @property
    def interactive(self) -> bool:
        """titan marks this command as one that may prompt or open an interactive UI."""
        return bool(getattr(self.meta, "interactive", False))

    @property
    def advanced(self) -> bool:
        """For studying the game's files, not using what's in them: Advanced only."""
        return bool(getattr(self.meta, "advanced", False))

    @property
    def game(self) -> str:
        """The one titan game it's for, where others share its group; "" = the group's in general."""
        return str(getattr(self.meta, "game", ""))

    @property
    def results(self) -> list[str]:
        """What titan says the command produces ("image", "table", "files", ...); [] = unknown."""
        return list(getattr(self.meta, "results", ()) or ())

    @property
    def has_recipe(self) -> bool:
        """titan describes the TOML recipe that runs this wizard without prompts."""
        return bool(getattr(self.meta, "recipe", None))

    def recipe(self):
        """titan's ``RecipeSpec`` for this wizard, or ``None``. Imports the recipe module.

        A page fills in its fields, writes ``spec.to_toml(values)`` to a file and
        passes that file to ``spec.param`` (``--config``), so the command never prompts.
        """
        load = getattr(self.meta, "recipe_spec", None)
        return load() if load and self.has_recipe else None

    def given_params(self, args: list[str]) -> set[str]:
        """Names of the parameters a command line (after the command name) sets."""
        by_opt = {o: p for p in self.params for o in (*p.opts, *p.secondary_opts)}
        positional = [p.name for p in self.params if p.kind == "argument"]
        given: set[str] = set()
        tokens = iter(args)
        for token in tokens:
            if token.startswith("-") and token != "-":
                opt, has_value, _ = token.partition("=")
                param = by_opt.get(opt)
                if param is None:
                    continue
                given.add(param.name)
                if not param.is_flag and not has_value:
                    next(tokens, None)
            elif positional:
                given.add(positional.pop(0))
        return given

    def prompts(self, args: list[str]) -> bool:
        """Whether running with *args* will prompt, so it needs a terminal."""
        if "--help" in args:  # Click prints help and exits before the command runs
            return False
        prompts = getattr(self.meta, "prompts", None)
        return bool(prompts and prompts(self.given_params(args)))

    @staticmethod
    def long_opt(param: "Param") -> str:
        """The readable spelling of an option (``--output`` over ``-o``)."""
        return next((o for o in param.opts if o.startswith("--")), param.opts[0])

    @property
    def resources(self) -> dict[str, str]:
        """titan's ``{parameter: install resource}``: inputs titan fills from the install."""
        return dict(getattr(self.meta, "resources", {}) or {})

    def parent_of(self, name: str) -> tuple[str, str] | None:
        """``(parent, "set" | "off")`` when titan lays *name* out under another option:
        shown while the parent is set (``option_groups``) or while a flag is off
        (``option_alternatives``)."""
        for when, table in (("set", "option_groups"), ("off", "option_alternatives")):
            for parent, children in (getattr(self.meta, table, {}) or {}).items():
                if name in children:
                    return parent, when
        return None

    def set_of(self, name: str) -> str:
        """The title of the option set titan puts *name* in (``option_sets``), or ``""``."""
        for title, names in (getattr(self.meta, "option_sets", {}) or {}).items():
            if name in names:
                return title
        return ""

    def children_of(self, name: str) -> list[str]:
        """The options titan lays out under *name*, those shown while it is set first."""
        return [
            child
            for table in ("option_groups", "option_alternatives")
            for child in (getattr(self.meta, table, {}) or {}).get(name, ())
        ]

    def label_of(self, param: "Param") -> str:
        """What a form calls *param*: titan's ``labels``, else the option's own name
        (``--save`` -> "Save", not its Python name ``gamedat``)."""
        label = (getattr(self.meta, "labels", {}) or {}).get(param.name)
        if label:
            return label
        name = self.long_opt(param).lstrip("-") if param.opts else param.name
        return name.replace("-", " ").replace("_", " ").capitalize()

    def default_of(self, param: "Param") -> str:
        """What leaving *param* out amounts to: titan's ``defaults``, else the signature's."""
        return (getattr(self.meta, "defaults", {}) or {}).get(param.name, param.default)

    def is_set(self, name: str, values: dict) -> bool:
        """Whether option *name* is on (a flag) or given (a value) in a form's *values*."""
        param = next((p for p in self.params if p.name == name), None)
        if param is None:
            return False
        value = values.get(name)
        if param.is_flag:
            return (
                self.default_of(param).lower() == "true"
                if value is None
                else bool(value)
            )
        if isinstance(value, (list, tuple)):
            return any(str(v).strip() for v in value)
        return value not in (None, False) and bool(str(value).strip())

    def shown(self, name: str, values: dict) -> bool:
        """Whether a form shows *name*: its parent (if any) is in the state that uses it."""
        link = self.parent_of(name)
        if link is None:
            return True
        parent, when = link
        on = self.is_set(parent, values) and self.shown(parent, values)
        return (
            on
            if when == "set"
            else (not self.is_set(parent, values)) and self.shown(parent, values)
        )

    def form_argv(self, values: dict) -> list[str]:
        """Arguments for a form's *values* (``{parameter name: text or bool}``):
        positionals in order, then options; empty values and a choice's fixed default
        are left out, so titan's own defaults (and what it fills from the install) apply.
        A default titan works out (``CommandMeta.defaults``) can differ with the other
        options (U6 maps: 25%, but a crop is full size), so picking it does send it."""
        positional: list[str] = []
        options: list[str] = []
        for param in self.params:
            if not self.shown(param.name, values):
                continue  # under an option that is off: it would mean nothing
            value = values.get(param.name)
            if param.is_flag:
                default_on = self.default_of(param).lower() == "true"
                if value is True and not default_on and param.opts:
                    options.append(self.long_opt(param))
                elif value is False and default_on and param.secondary_opts:
                    options.append(param.secondary_opts[0])
                continue
            if isinstance(value, (list, tuple)):  # a repeatable option: once per value
                if param.opts:
                    for item in (str(v).strip() for v in value):
                        if item:
                            options += [self.long_opt(param), item]
                continue
            text = "" if value is None or value is False else str(value).strip()
            if not text or (param.choices and text == param.default):
                continue  # titan's default applies anyway
            if param.kind == "argument":
                positional.append(text)
            elif param.opts:
                options += [self.long_opt(param), text]
        return positional + options

    def argv(self) -> list[str]:
        return [self.group, self.name] if self.group else [self.name]

    def to_qml(self) -> dict:
        return {
            "group": self.group,
            "name": self.name,
            "help": self.help,
            "summary": self.summary,
            "subject": self.subject,
            "subjectLabel": subject_label(self.subject),
            "actionLabel": dict(actions()).get(self.action, ""),
            "invocation": "titan " + " ".join(self.argv()),
            "interactive": self.interactive,
            "results": self.results,
            "hasRecipe": self.has_recipe,
            "params": [vars(p) for p in self.params],
        }


def _type_name(p) -> str:
    t = getattr(p, "type", None)  # typer < 0.29 / plain click
    if t is not None:
        return str(getattr(t, "name", t)).lower()
    desc = getattr(p, "type_descriptor", None)  # typer >= 0.29
    ann = getattr(desc, "annotation", None)
    return getattr(ann, "__name__", str(ann or "")).lower()


def _choices(p) -> list[str]:
    choices = getattr(
        getattr(p, "type", None), "choices", None
    )  # click Choice / TyperChoice
    if choices is None:  # typer >= 0.29 describes the annotation instead
        import typing

        ann = getattr(getattr(p, "type_descriptor", None), "annotation", None)
        for candidate in (ann, *typing.get_args(ann)):  # Optional[Literal[...]] too
            if typing.get_origin(candidate) is typing.Literal:
                choices = typing.get_args(candidate)
                break
    return [str(choice) for choice in choices or ()]


def _default(p) -> str:
    value = getattr(p, "default", None)
    if (
        value is None
        or callable(value)
        or type(value).__name__ in ("Sentinel", "_Missing")
    ):
        return ""
    return str(value)


def _param(p) -> Param:
    return Param(
        name=p.name or "",
        kind=getattr(p, "param_type_name", "option"),
        opts=list(getattr(p, "opts", []) or []),
        secondary_opts=list(getattr(p, "secondary_opts", []) or []),
        required=bool(getattr(p, "required", False)),
        is_flag=bool(getattr(p, "is_flag", False)),
        type_name=_type_name(p),
        default=_default(p),
        help=(getattr(p, "help", None) or "").strip(),
        choices=_choices(p),
        multiple=bool(getattr(p, "multiple", False)),
    )


def _command_metas() -> dict:
    """titan's ``{command path: CommandMeta}``."""
    from titan import _meta

    return _meta.command_metas()


def _command(group: str, name: str, cmd, metas: dict) -> Command:
    text = (cmd.help or "").strip()
    summary = (getattr(cmd, "short_help", None) or text.split("\n\n", 1)[0]).strip()
    summary = " ".join(summary.split())
    params = [
        _param(p)
        for p in cmd.params
        if p.name != "help" and not getattr(p, "hidden", False)
    ]
    path = (group, name) if group else (name,)
    meta = metas.get(path)
    kinds = getattr(meta, "params", {}) or {}
    for param in params:
        param.meaning = kinds.get(param.name, "")
    # titan tags every visible command with both.
    subject, action = getattr(meta, "subject", ""), getattr(meta, "action", "")
    return Command(group, name, text, summary, subject, action, params, meta)


_tree: dict[str, list[Command]] | None = None
_lock = threading.Lock()


def load_tree() -> dict[str, list[Command]]:
    """``{group: [Command]}`` with root commands under ``""``. Imports titan.cli (~2 s), cached."""
    global _tree
    with _lock:
        if _tree is None:
            import typer.main
            from titan.cli import app

            root = typer.main.get_command(app)
            metas = _command_metas()
            tree: dict[str, list[Command]] = {"": []}
            for name, cmd in root.commands.items():
                if getattr(cmd, "hidden", False):
                    continue
                sub = getattr(cmd, "commands", None)
                if sub is None:
                    tree[""].append(_command("", name, cmd, metas))
                else:
                    tree[name] = [
                        _command(name, sname, scmd, metas)
                        for sname, scmd in sub.items()
                        if not getattr(scmd, "hidden", False)
                    ]
            _tree = tree
        return _tree


def commands_for(game) -> list[Command]:
    """Every titan command a workspace for *game* (a catalog.Game) should offer."""
    tree = load_tree()
    out = list(tree.get(game.cli_group, []))
    for group in game.shared_groups:
        out.extend(tree.get(group, []))
    if game.shared_root:
        out.extend(c for c in tree[""] if c.name.startswith(game.shared_root))
    if game.part:  # one that needs no install has only the commands that name it
        free = game.part in dict(game.free)
        out = [c for c in out if c.game == game.part or not (c.game or free)]
    return out
