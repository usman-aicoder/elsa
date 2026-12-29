"""profile.md: the onboarding answers - family, monthly budget, important dates, notes.

Written whole by the backend (onboarding and the Settings page edit it as one form), so it
is rendered from the model rather than edited line by line. Readable and hand-fixable:

    # Profile
    ## Family
    - Sara | wife | 1990-05-12
    - Adam | son |
    ## Monthly budget
    - 15000.00
    ## Important dates
    - 08-20 | Wedding anniversary | 2015
    ## Notes
    - We eat vegetarian on Mondays
"""

from datetime import date
from datetime import date as Date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field, field_validator, model_validator

from app.storage.models import ParseWarning

FILE = "profile.md"


def _clean(value: str) -> str:
    value = " ".join(value.split())  # no newlines: one entry is one line
    if "|" in value:
        raise ValueError("cannot contain '|'")
    return value


class FamilyMember(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    relation: str = Field(default="", max_length=40)
    birthday: Date | None = None

    @field_validator("name", "relation", mode="before")
    @classmethod
    def one_line(cls, v):
        return _clean(v) if isinstance(v, str) else v


class ImportantDate(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    month: int = Field(ge=1, le=12)
    day: int = Field(ge=1, le=31)
    year: int | None = Field(default=None, ge=1900, le=2100)  # the first one, if known

    @field_validator("label", mode="before")
    @classmethod
    def one_line(cls, v):
        return _clean(v) if isinstance(v, str) else v

    @model_validator(mode="after")
    def real_day(self) -> "ImportantDate":
        date(self.year or 2000, self.month, self.day)  # 2000 is a leap year: 29 Feb is fine
        return self


class Profile(BaseModel):
    family: list[FamilyMember] = Field(default=[], max_length=20)
    monthly_budget: Decimal | None = Field(default=None, gt=0, le=10_000_000, decimal_places=2)
    important_dates: list[ImportantDate] = Field(default=[], max_length=50)
    notes: list[str] = Field(default=[], max_length=30)

    @field_validator("notes", mode="before")
    @classmethod
    def clean_notes(cls, v):
        if not isinstance(v, list):
            return v
        notes = [" ".join(str(n).split()) for n in v]
        if any(len(n) > 300 for n in notes):
            raise ValueError("a note can be at most 300 characters")
        return [n for n in notes if n]


def render_profile(p: Profile) -> str:
    lines = ["# Profile", "## Family"]
    lines += [
        f"- {m.name} | {m.relation} | {m.birthday.isoformat() if m.birthday else ''}".rstrip()
        for m in p.family
    ]
    lines.append("## Monthly budget")
    if p.monthly_budget is not None:
        lines.append(f"- {p.monthly_budget.quantize(Decimal('0.01'))}")
    lines.append("## Important dates")
    lines += [
        f"- {d.month:02d}-{d.day:02d} | {d.label}" + (f" | {d.year}" if d.year else "")
        for d in p.important_dates
    ]
    lines.append("## Notes")
    lines += [f"- {n}" for n in p.notes]
    return "\n".join(lines) + "\n"


def parse_profile(text: str) -> tuple[Profile, list[ParseWarning]]:
    family: list[FamilyMember] = []
    dates: list[ImportantDate] = []
    notes: list[str] = []
    budget: Decimal | None = None
    warnings: list[ParseWarning] = []
    section = ""

    def warn(line_no: int, raw: str, reason: str) -> None:
        warnings.append(ParseWarning(file=FILE, line_no=line_no, text=raw, reason=reason))

    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if not line.startswith("- "):
            continue
        fields = [f.strip() for f in line[2:].split("|")]
        try:
            if section == "family":
                name, relation, born = (fields + ["", ""])[:3]
                birthday = Date.fromisoformat(born) if born else None
                family.append(FamilyMember(name=name, relation=relation, birthday=birthday))
            elif section == "monthly budget":
                budget = Decimal(fields[0])
            elif section == "important dates":
                month, day = (int(x) for x in fields[0].split("-"))
                year = int(fields[2]) if len(fields) > 2 and fields[2] else None
                dates.append(ImportantDate(label=fields[1], month=month, day=day, year=year))
            elif section == "notes":
                notes.append(line[2:].strip())
        except (ValueError, IndexError, InvalidOperation) as exc:
            warn(line_no, raw, f"could not read this line ({type(exc).__name__})")
    try:
        profile = Profile(family=family, monthly_budget=budget, important_dates=dates, notes=notes)
    except ValueError:
        profile = Profile(family=family, important_dates=dates, notes=notes[:30])
        warn(0, "", "monthly budget or notes out of range")
    return profile, warnings
