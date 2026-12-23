---
title: Features
description: What Skolastix does today, and what its roadmap plans.
---

# Features

Skolastix is a school management suite for French secondary schools (collèges, lycées and combined
"cités scolaires"), organized as **modules** around a shared **core**: school, classes, teachers,
students, accounts and permissions. Its first application, **Klepsydrix**, builds timetables. This
page describes what exists today; every screen is detailed in the
[school head guide](./guide/latest/school-head-guide) (in French).

## Model the school {#model}

Everything the timetable needs is described in the application: classes, class parts and student
groups, teachers and staff, rooms and room groups, subjects, equipment, the school calendar
(holidays, A/B week alternation) and the time grid.

Rather than typing everything in, schools usually start from an **STS-web export** (the French
ministry's school structure system): classes, groups, teachers and curricula (MEF) arrive in a
single import. At the end, the timetable and the groups go back to STS-web through an upload export.

![The list of classes](./guide/latest/screenshots/chef_etablissement/divisions-list.png){.screenshot}

## Prepare the school year {#school-year}

From the curricula (MEF) and the **TRMD** (the table allocating teaching hours by subject),
Klepsydrix computes the hours needed, distributes the teachers' **workloads** and **automatically
generates courses and groups** — options, specialties and split classes included.

![The TRMD](./guide/latest/screenshots/chef_etablissement/trmd.png){.screenshot}

## Schedule courses automatically {#scheduling}

The wishes and constraints of each resource (a teacher unavailable on Wednesday afternoons, a
maximum number of hours per day for a class, the travel time between two sites, a course that must
not overlap the break…) are entered before the computation. The **SolverForge** constraint solver,
written in Rust, then places the courses, assigns rooms and optimizes the whole timetable, A/B
weeks included.

By default it runs **in the browser** (WebAssembly): no powerful computing server is needed, and
the data stays on the workstation during the computation. It can also run on the server. The page
[How the software computes](./guide/latest/how-the-software-computes) explains, without jargon,
the strict rules, the objectives and the score.

![The wishes and constraints of a class](./guide/latest/screenshots/chef_etablissement/divisions-preferences.png){.screenshot}

## Fine-tune by hand {#adjusting}

After the computation, the timetable is adjusted by **drag and drop**, instantly, like in a desktop
application. A **heatmap** shows, for the selected course or the one being moved, the free slots,
those where it would make the timetable worse and those where it cannot go. Hovering a slot shows
a tooltip that says why, in plain words (in French: "Prof Teacher_9 a déjà Maths avec 6B", the
teacher already has maths with 6B).

Clicking a course opens its **card**, pinned next to it: the teacher, the class or the room can be
changed without leaving the grid, and the course can be locked so that later computations leave it
in place.

![The card of a course, the heatmap and the tooltip of a conflicting slot](./guide/latest/screenshots/chef_etablissement/timetable-course-sheet.png){.screenshot}

One rule has no exception: a timetable can **never** be saved with an overlap on a resource (a
class, a teacher or a room in two places at once).

## Use it every day {#daily-use}

- The **viewer** shows the timetable of a class, a teacher or a room, or of several side by side.
  Its pickers search as you type and show the courses still to be placed; arrows step from one
  class to the next. Display settings (weeks, period, layout) are kept from one visit to the next.
- **PDF printing** produces the weekly grid of one or several resources in a single document, in
  the language of its recipient.
- **Accounts and permissions** are managed per school; sign-in can go through a federated identity
  provider (OpenID Connect, for instance EduConnect).
- An optional **assistant** answers questions in natural language ("which rooms are free on Monday
  at 10?"), connected to a language model chosen by the school — see
  [Choosing an LLM provider](./guide/latest/choosing-an-llm-provider).

## Free and self-hostable {#free-software}

Skolastix is free software, released under the **GNU AGPL v3** license: anyone may use, study,
modify and redistribute it, and any modified version made available online must remain free.

- **On a server**: a single instance hosts several schools, each in its own database (SQLite or
  PostgreSQL), with its own data and accounts.
- **On a Windows workstation**, without administrator rights: a standalone distribution bundles all
  of Skolastix.

The [super-administrator guide](./guide/latest/super-administrator-guide) details how to install,
configure and secure an instance.

## What's next?

The [roadmap](https://github.com/Skolastix/skolastix/blob/main/specs/roadmap.md) notably plans the
weekly timetable (substitutions, absences, room changes), generic imports and exports (CSV,
spreadsheets), class councils, parent-teacher meetings and the translation of the interface. Your
needs shape the priorities: talk about them on [the forum](https://skolastix.discourse.group/).
