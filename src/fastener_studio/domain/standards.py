"""Standard identity, kept strictly separate from fastener classification.

A standard identity names *which published standard edition* a dataset claims to
implement. It never describes the fastener: geometry, drive and size live in the
classification and the dataset body. Two datasets may implement the same
fastener family under different identities (for example a DIN and an ISO
counterpart) and are not interchangeable unless their dimensions prove it.

A user preference may be incomplete (system + number is enough) or precise down
to edition, form and dataset identifier. Incomplete preferences are only
accepted when exactly one eligible dataset matches; multiple editions or forms
are reported as ambiguous rather than guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SYSTEMS = frozenset({"ISO", "DIN", "SYNTH", "EN", "ANSI", "JIS"})

_NUMBER_RE = re.compile(r"^[0-9]{1,5}(?:-[0-9]{1,3})?$")
_PART_RE = re.compile(r"^[0-9A-Za-z]{1,8}$")
_FORM_RE = re.compile(r"^[A-Za-z0-9]{1,8}$")
_EDITION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,31}$")
_DATASET_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
_REVISION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")
SCHEMA_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+$")


class StandardIdentityError(ValueError):
    """A standard identity or preference is structurally invalid."""


def _normalise(system: str, number: str, part: str | None) -> tuple[str, str, str | None]:
    normalised_system = str(system).strip().upper()
    normalised_number = str(number).strip()
    normalised_part = str(part).strip() if part is not None else None
    if normalised_system not in SYSTEMS:
        raise StandardIdentityError(
            f"standard.system must be one of {', '.join(sorted(SYSTEMS))}; "
            f"got {normalised_system!r}."
        )
    if not _NUMBER_RE.fullmatch(normalised_number):
        raise StandardIdentityError(
            "standard.number must be digits, optionally with a part suffix (7380-1); "
            f"got {normalised_number!r}."
        )
    if normalised_part is not None and not _PART_RE.fullmatch(normalised_part):
        raise StandardIdentityError(f"standard.part is invalid: {normalised_part!r}.")
    return normalised_system, normalised_number, normalised_part


@dataclass(frozen=True, slots=True)
class StandardIdentity:
    """Unambiguous identity of one standard edition and its dataset."""

    system: str
    number: str
    edition: str
    dataset_id: str
    schema_version: str
    dataset_revision: str
    part: str | None = None
    form: str | None = None

    def __post_init__(self) -> None:
        system, number, part = _normalise(self.system, self.number, self.part)
        edition = str(self.edition).strip()
        dataset_id = str(self.dataset_id).strip()
        schema_version = str(self.schema_version).strip()
        revision = str(self.dataset_revision).strip()
        form = str(self.form).strip() if self.form is not None else None

        if not _EDITION_RE.fullmatch(edition):
            raise StandardIdentityError(f"standard.edition is invalid: {edition!r}.")
        if form is not None and not _FORM_RE.fullmatch(form):
            raise StandardIdentityError(f"standard.form is invalid: {form!r}.")
        if not _DATASET_ID_RE.fullmatch(dataset_id):
            raise StandardIdentityError(
                "dataset_id must be lower-case letters, digits, '.', '_' or '-' "
                f"(3-64 chars); got {dataset_id!r}."
            )
        if not SCHEMA_VERSION_RE.fullmatch(schema_version):
            raise StandardIdentityError(f"schema_version is invalid: {schema_version!r}.")
        if not _REVISION_RE.fullmatch(revision):
            raise StandardIdentityError(f"dataset_revision is invalid: {revision!r}.")

        object.__setattr__(self, "system", system)
        object.__setattr__(self, "number", number)
        object.__setattr__(self, "edition", edition)
        object.__setattr__(self, "dataset_id", dataset_id)
        object.__setattr__(self, "schema_version", schema_version)
        object.__setattr__(self, "dataset_revision", revision)
        object.__setattr__(self, "part", part)
        object.__setattr__(self, "form", form)

    @property
    def designation(self) -> str:
        """Human-readable designation, e.g. ``ISO 4017:2022`` or ``ISO 7380-1:2011``."""

        suffix = f"-{self.part}" if self.part else ""
        text = f"{self.system} {self.number}{suffix}:{self.edition}"
        if self.form:
            text += f" form {self.form}"
        return text

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.system, self.number, self.part)

    def matches(self, preference: "StandardPreference") -> bool:
        return preference.matches(self)


@dataclass(frozen=True, slots=True)
class StandardPreference:
    """An explicit standard request; matched exactly, never widened or substituted.

    ``system`` and ``number`` are required. The remaining fields narrow the
    request; omitted fields are wildcards only while the match is unique.
    """

    system: str
    number: str
    part: str | None = None
    edition: str | None = None
    form: str | None = None
    dataset_id: str | None = None

    def __post_init__(self) -> None:
        system, number, part = _normalise(self.system, self.number, self.part)
        edition = str(self.edition).strip() if self.edition is not None else None
        form = str(self.form).strip() if self.form is not None else None
        dataset_id = str(self.dataset_id).strip() if self.dataset_id is not None else None

        if edition is not None and not _EDITION_RE.fullmatch(edition):
            raise StandardIdentityError(f"preferred standard edition is invalid: {edition!r}.")
        if form is not None and not _FORM_RE.fullmatch(form):
            raise StandardIdentityError(f"preferred standard form is invalid: {form!r}.")
        if dataset_id is not None and not _DATASET_ID_RE.fullmatch(dataset_id):
            raise StandardIdentityError(f"preferred dataset_id is invalid: {dataset_id!r}.")

        object.__setattr__(self, "system", system)
        object.__setattr__(self, "number", number)
        object.__setattr__(self, "part", part)
        object.__setattr__(self, "edition", edition)
        object.__setattr__(self, "form", form)
        object.__setattr__(self, "dataset_id", dataset_id)

    @property
    def designation(self) -> str:
        suffix = f"-{self.part}" if self.part else ""
        text = f"{self.system} {self.number}{suffix}"
        if self.edition:
            text += f":{self.edition}"
        if self.form:
            text += f" form {self.form}"
        if self.dataset_id:
            text += f" [{self.dataset_id}]"
        return text

    @property
    def key(self) -> tuple[str, str, str | None]:
        return (self.system, self.number, self.part)

    def matches(self, identity: StandardIdentity) -> bool:
        if identity.system != self.system or identity.number != self.number:
            return False
        if self.part is not None and identity.part != self.part:
            return False
        if self.edition is not None and identity.edition != self.edition:
            return False
        if self.form is not None and identity.form != self.form:
            return False
        if self.dataset_id is not None and identity.dataset_id != self.dataset_id:
            return False
        return True


#: Systems in default preference order. Only ISO currently precedes the rest;
#: remaining systems are ordered alphabetically for determinism.
DEFAULT_SYSTEM_PRIORITY: tuple[str, ...] = ("ISO",)


def preference_sort_key(identity: StandardIdentity) -> tuple[object, ...]:
    """Deterministic tie-breaking order.

    ISO first, then system, number, part, edition, form and dataset id. This is a
    deterministic tie-break only: it is **not** a claim about which edition is
    current. Default resolution refuses to choose between multiple editions or
    forms of the same standard instead of relying on this order.
    """

    try:
        rank = DEFAULT_SYSTEM_PRIORITY.index(identity.system)
    except ValueError:
        rank = len(DEFAULT_SYSTEM_PRIORITY)
    return (
        rank,
        identity.system,
        identity.number,
        identity.part or "",
        identity.edition,
        identity.form or "",
        identity.dataset_id,
    )
