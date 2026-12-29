# Circles — the important people in my life

A new **Circles** tab. Everyone who matters goes into circles such as Family, Friends and Colleagues, like Google+ Circles did. Open a person to see their name, birthday and phone number.

Status: **built** on `design-refresh` (2026-10-31). Events with people (appointments, meetings, trips, visits; §2.5) added 2026-11-01. Not built yet: the optional home tile (§3.1) and onboarding writing straight into the Family circle (the one-time import covers people added before Circles was first opened).

---

## 1. Goals and non-goals

### Goals
- Up to **5 circles**. Family, Friends and Colleagues are there from the start; two more can be added with any name ("Neighbours", "Cricket club"). Every circle can be renamed or removed.
- Add a person once and put them in **one or more circles**. Sara can be in both Family and Friends.
- Person details: **name**, **date of birth** (full date, or day and month only), **phone number** and an optional short **note**.
- Open a person to see the details. Call or text them in one tap on a phone, or copy the number.
- Birthdays from Circles show in the **important-dates banner**, the **Upcoming** tile and the tablet display ("Omar turns 40 in 3 days").
- Works with a mouse, touch and the keyboard, on a phone, a tablet and a laptop.

### Non-goals (for now)
- Photos. People get initials on a coloured disc. Photos can come later, using the wallpaper upload code.
- Syncing with phone contacts or Google, and import/export (vCard).
- Email, address and social profiles.
- Needle commands ("add Omar to Friends"). Forms only for now.
- Sharing or following, as on Google+. This is a private address book.

---

## 2. Backend — kept light

There are no new packages and no database. The data is one Markdown file, read through the existing `DataStore` cache, so it adds next to nothing to RAM.

### 2.1 Data file: `~/elsa-data/circles.md`

```
# Circles
## Circles
- c-1a2b | Family | 1
- c-3c4d | Friends | 2
- c-5e6f | Colleagues | 3
## People
- p-7a8b | Sara Khan | 1990-05-12 | +46 70 123 45 67 | c-1a2b c-3c4d | Loves tulips
- p-9c0d | Omar | 05-28 | +46 73 555 01 02 | c-3c4d |
- p-e1f2 | Lena Berg | | | c-5e6f | Team lead
```

**Circle line:** `id | name | colour slot`
- The colour slot is a number from 1 to 5, fixed when the circle is created.
- Each slot maps to one tint in the frontend. Colour therefore follows the circle: deleting a circle never repaints the others.

**Person line:** `id | name | birthday | phone | circle ids | note`

| Field | Format |
|---|---|
| Birthday | `YYYY-MM-DD`, or `MM-DD` when the year is unknown, or empty |
| Phone | Free text made of digits, spaces, `+ - ( )`, up to 30 characters. Stored as typed; a `tel:` link is built by stripping everything except `+` and digits. |
| Circle ids | Space-separated. Empty means "not in a circle yet". |

The usual data-file rules (PROJECT.md §7) apply:
- short IDs (`c-` for circles, `p-` for people)
- atomic writes
- single-line edits by ID
- unreadable lines are kept and shown as warnings
- the file is included in the nightly backup

New lines go at the end of their own section. This needs one small helper in `storage/writer.py` (`insert_in_section`) next to `append_line`.

### 2.2 Limits and validation (Pydantic)

| Item | Limit |
|---|---|
| Circles | at most 5; name 1–30 characters, unique (ignoring case) |
| People | at most 500 |
| Name | 1–60 characters |
| Note | up to 200 characters |
| Birthday | a real day, not in the future; 29 Feb allowed |

- No text field may contain `|` or a line break; the existing `_clean` rule enforces this.
- Unknown circle ids in a person are rejected with 422.

### 2.3 API (`app/api/circles.py`)

| Method and path | Purpose |
|---|---|
| `GET /api/circles` | Everything in one call: `{circles: [{id, name, slot, count}], people: [...]}` |
| `POST /api/circles` | New circle. Returns 409 when there are already 5. |
| `PUT /api/circles/{id}` | Rename it |
| `DELETE /api/circles/{id}` | Remove it. Its people stay and just leave that circle. |
| `POST /api/people` | Add a person |
| `PUT /api/people/{id}` | Edit details and circles |
| `DELETE /api/people/{id}` | Remove a person |
| `PUT /api/people/{id}/circles` | Body `{add?: id, remove?: id}`. Used by drag-and-drop, so a drop doesn't resend the whole person. |

One `services/circles.py` function sits behind each route, as with calendar and reminders. That way Needle can use the same functions later.

### 2.4 Links to existing features

**Birthdays.** `services/profile.upcoming_dates` also reads people with a birthday from Circles:
- the label is "Omar's birthday"
- `turns` is only set when the year is known
- after the import below, the same name never appears twice

**Profile "Family" (one-time import).**
- `profile.md` already has a Family list. The first time `circles.md` doesn't exist, the backend creates it with the three starting circles and copies each family member into **Family**.
- The relation ("wife") goes into the note.
- From then on, Circles is the one place for people:
  - Onboarding's family step writes to the Family circle.
  - The Settings page's Family section becomes a link to Circles.
- `profile.md` is left untouched, so nothing is lost.

**Qwen facts.** These get names, circles and birthdays only, so Qwen can answer "whose birthday is next?".

**Privacy.**
- Phone numbers and notes are never sent to Qwen, to Perplexity or to the logs.
- Like everything else, the data stays on the Pi and on the home network.

### 2.5 Events: appointments, meetings, trips and visits (built 2026-11-01)

Things I do with my people: a doctor's appointment for my mother, a parent meeting, a trip to Lahore, a visit to a friend's new flat. Each is linked to the people who join, and the dated ones also show in the calendar and the important dates.

**Data:** a third section in `circles.md`.

```
## Events
- v-5e6f | travel | Trip to Lahore | 2026-12-20 | | Lahore | p-7a8b p-9c0d | Bring gifts
- v-6a7b | appointment | Dentist with Sara | 2026-11-12 | 14:30 | Odenplan | p-7a8b
- v-7c8d | visit | | | | | p-9c0d | Omar's new flat
```

**Event line:** `id | kind | title | date | time | place | people | note`. **Every field but the id may be empty**, so an event can be jotted down and filled in later. At least one field must be filled in.

| Field | Format |
|---|---|
| Kind | `appointment`, `meeting`, `travel`, `visit`, `other` or empty |
| Title | up to 80 characters. Without a title it is called by its kind ("Visit"), or "Event". |
| Date | `YYYY-MM-DD` or empty. Past dates are allowed, for a record of what happened. |
| Time | `HH:MM` or empty (all day) |
| Place | up to 80 characters |
| People | person ids, space-separated, at most 20. Unknown ids are refused (422). |
| Note | up to 300 characters |

- At most 1000 events.
- **Deleting a person** keeps their events, without them.
- Why `circles.md` and not `calendar.md`:
  - An event may have no date yet, and the calendar file needs one.
  - The people are linked by id.
  - `calendar.md` and Needle's tools stay unchanged.

**API:**

| Method and path | Purpose |
|---|---|
| `GET /api/circles` | Now also returns `events`, by date, with undated ones last |
| `POST /api/circles/events` | Add an event (201) |
| `PUT /api/circles/events/{id}` | Edit it |
| `DELETE /api/circles/events/{id}` | Remove it |

**Where the events show:**
- **Calendar.** `DataStore.events()` merges the dated events into everything that reads the calendar:
  - the Calendar page
  - This week and Upcoming
  - the morning briefing
  - "what's on Friday?" in chat
  - Qwen's facts

  They carry `source: "circles"`, the kind, the people's names and the note. On the Calendar page, Edit and Delete for them go to the Circles routes, and the edit uses the Circles form.
- **Important dates** (banner, tile and the "Coming up" popup): dated events in the next 60 days, with who joins and an icon for the kind.
- **Qwen** gets the title, time, place and the names of who joins. **Never the note.**

**Frontend:**
- **Circles page:** a tile, "Appointments, meetings, trips and visits".
  - It lists events coming up, then the ones without a date, then "Past events (n)".
  - **Add event** comes with the selected people already ticked.
- **Person popup:** that person's events, and **Add event** with them already joining. After saving, the popup returns to the person.
- **Event form:**
  - **Kind** chips; tap again to clear.
  - Title, Date, Time and Place.
  - **Who joins** chips, with a search box from 13 people.
  - Note.
  - Nothing is required, but at least one field must be filled in.
  - A `|` typed in a text field is saved as `/`.

---

## 3. Frontend

### 3.1 Where it lives
- A new **Circles** route at `/circles`, in the main nav after Notes.
- An optional "Circles" home tile in Settings → Home screen, off by default. It shows the next birthday and the number of people.

### 3.2 Layout on a laptop or tablet (like the Google+ screen)

```
 Circles                                         [ Search people… ] [ + Add person ]
 12 people in 4 circles

 ┌ People ─────────────────────────────────────────────────────────────────────┐
 │ All · Not in a circle · Family · Friends · Colleagues      (filter chips)   │
 │  (SK) Sara Khan   (O) Omar   (LB) Lena Berg   (AH) Ali H.   …  (scrolls)    │
 └─────────────────────────────────────────────────────────────────────────────┘
              ↓  Drag people onto a circle — or select them and tap a circle

      ╭───────╮      ╭───────╮      ╭───────╮      ╭───────╮      ┌┄┄┄┄┄┄┄┐
      │Family │      │Friends│      │Collea-│      │Cricket│      ┆  New  ┆
      │   4   │      │   6   │      │ gues 3│      │   2   │      ┆ circle┆
      ╰───────╯      ╰───────╯      ╰───────╯      ╰───────╯      └┄┄┄┄┄┄┄┘
```

**People strip**
- Each person is a glass card: initials disc, name, and a small dot for each of their circles.
- Clicking a card selects it, shown with an accent ring. Selection works like the "Selected (1)" tab in the screenshot.
- Double-click or Enter opens the person.

**Circle bubbles**
- Large round discs in the circle's tint, showing the name and the count in figure style.
- The drop target glows while a person is dragged over it.
- The dashed "New circle" disc is hidden once there are 5 circles.

**Adding people to circles**
- *Drag and drop* with a mouse or pen (HTML drag events). Dropping a person on "New circle" creates the circle and adds them.
- *Select, then tap a circle* on touch screens and for the keyboard. Each bubble then reads "Add 2 to Friends".
- While someone is selected, a small bar appears with "Remove from Friends", "Clear selection" and "Open".

**Inside a circle**
- Clicking a bubble opens a sheet listing its members.
- Members sit around the circle on wide screens and in a list on phones.
- The sheet has "Rename circle" and "Remove circle".

### 3.3 Person sheet (popup)

```
 ╭──────────────────────────────────────────╮
 │   (SK)  Sara Khan                        │
 │         ● Family  ● Friends              │
 │                                          │
 │   Birthday   12 May 1990 · turns 37      │
 │              in 193 days                 │
 │   Phone      +46 70 123 45 67            │
 │              [ Call ] [ Message ] [Copy] │
 │   Note       Loves tulips                │
 │                                          │
 │   [ Edit ]                    [ Delete ] │
 ╰──────────────────────────────────────────╯
```

- Edit uses the shared field styles in `FormParts`.
- Circles are chosen with `ToggleChip`s: one chip per circle, several can be on.
- The birthday is a date field with a "Year unknown" toggle chip. When the toggle is on, the year part is ignored.
- The phone field uses `type="tel"` and `inputmode="tel"`.

### 3.4 Phone layout
- One column. The filter chips scroll sideways.
- The circles sit in a 2-column grid of smaller bubbles above the people list.
- No drag on phones: select, then tap a circle.
- "Add person" is a round button at the bottom right, above the nav bar.

### 3.5 Colour

There are five fixed tints, one per slot: the accent first, then four that pass the palette validator against the light and the dark card surface.
- The circle name is always written next to its dot, so colour is never the only clue.
- Text stays in normal text colours.

---

## 4. Build steps

1. **Storage:**
   - model, parser and section-aware insert for `circles.md`
   - `DataStore.circles()`
   - first-run seed and the import from the profile's Family list
2. **Service and API:**
   - `services/circles.py`
   - `api/circles.py`
   - limits, 409 and 422 errors
   - backup `INCLUDE` gets `circles.md`
3. **Birthdays:** `upcoming_dates` reads Circles; names are de-duplicated against the profile family.
4. **Qwen facts:** names, circles and birthdays only.
5. **Frontend data:** types from the OpenAPI schema, `useCircles`, and optimistic mutations (same pattern as `useCrud`).
6. **Circles page:** people strip, filter chips, bubbles, selection and drop, then the circle sheet and the person sheet with the form.
7. **Nav:** the route, the optional home tile, and the link from the Settings Family section.
8. **Docs:**
   - PROJECT.md (§7 format, §9 API, decision log)
   - `data-sample/circles.md`
   - PI_SETUP note: nothing to install; restart the backend after pulling

## 5. Tests

**Backend (pytest)**
- Parse and render round trip, including `MM-DD` birthdays and empty fields.
- Unreadable lines are kept and shown as warnings.
- New lines land in the right section.
- A 6th circle → 409. Duplicate circle name → 409. Unknown circle id → 422. `|` in a name → 422. A future birthday → 422.
- Deleting a circle keeps its people and removes only that id from each of them.
- First run creates three circles and imports the profile's family. A second run does nothing.
- Upcoming dates include Circles birthdays, compute "turns" only when the year is known, and show no duplicate names.
- Qwen facts contain no phone numbers or notes.

**Frontend (Vitest + RTL)**
- The page lists the circles with their counts. The filter chips narrow the people list.
- Select a person and press "Add to Friends" → the request is sent and the count goes up.
- The person sheet shows the age and the days to their birthday, and builds the `tel:` link correctly.
- "New circle" is hidden at 5 circles.
- The form handles "Year unknown" and an empty phone.
- On an older backend (404), the page shows a friendly "Update the Pi" message instead of a blank page.

**Manual**
- Drag and drop on a laptop, and tap-to-add on a tablet and a phone.
- Light and dark, all four times of day.
- 375 px wide: no sideways scrolling.

## 6. Done when
- I can add 10 people across 4 circles in under 5 minutes on my phone.
- A birthday added in Circles appears in the dates banner and on the tablet display.
- All tests pass. `circles.md` is readable and still works after a hand edit.

## 7. Open questions
- Should the three starting circles be **Family, Friends, Colleagues**, or different names?
- Should "Not in a circle" people show by default, or only when that chip is chosen?
- Do we want a Circles tile on the home screen by default, or keep it off?
