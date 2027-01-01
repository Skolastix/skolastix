---
layout: home

hero:
  name: Skolastix
  text: The open-source suite that adapts to your school
  tagline: Its first two modules, school-year preparation and the yearly timetable, build the timetable of French lower and upper secondary schools (collèges and lycées), from preparing the school year to the printed timetable. A web browser is all you need.
  image:
    src: /logo.svg
    alt: Skolastix logo
  actions:
    - theme: brand
      text: Try it
      link: /en/demo
    - theme: alt
      text: Discover the features
      link: /en/features
    - theme: alt
      text: Join the forum
      link: https://skolastix.discourse.group/

features:
  - icon: 🪶
    title: Simple when your needs are simple
    details: You start with the essentials — classes, teachers, rooms, time grid. Advanced features stay out of the way; they remain folded until you need them.
    link: /en/features#adapts
    linkText: Learn more
  - icon: 🧩
    title: Complete when they are not
    details: Options, specialties, split classes, A/B weeks, several sites and travel times, half-board, detached students — everything is there the day your school needs it.
    link: /en/features#model
    linkText: Learn more
  - icon: 📋
    title: Prepare the school year
    details: Curricula (MEF), workloads, staffing table (TRMD) and allowance; courses and groups are generated from the teaching structure. The dashboard tracks each step.
    link: /en/features#school-year
    linkText: Learn more
  - icon: ⚙️
    title: The solver, then your hand
    details: The solver places the courses and assigns rooms without ever creating a conflict; you then adjust by drag and drop, guided by a heat map.
    link: /en/features#scheduling
    linkText: Learn more
  - icon: 🌐
    title: A browser is all you need
    details: Nothing to install on the user's computer — Skolastix runs on the school's server. At the office, at home or on a tablet.
    link: /en/features#daily-use
    linkText: Learn more
  - icon: 🔓
    title: Open source, free to install
    details: GNU AGPL v3 license. Anyone can install the server for free and help improve it. One server for several schools, or a standalone Windows workstation.
    link: /en/features#free-software
    linkText: Learn more
---

<div class="vp-doc" style="max-width: 1152px; margin: 4rem auto 0; padding: 0 24px;">

<DemoVideo />

## Timetabling that feels like a desktop application

![A class timetable in Skolastix](./guide/latest/screenshots/chef_etablissement/timetable-grid.png){.screenshot}

Skolastix brings the school's data, the computation and manual adjustments together in a single
interface. The computation runs in a *Web Worker*: the interface never freezes, even during a long
optimization.

## Where does the project stand?

Skolastix is under active development. Its first two modules, school-year preparation and the
yearly timetable, already cover the whole yearly cycle; the exchanges with STS-web and SIECLE are
still experimental. The roadmap then plans the day-to-day timetable (substitutions, absences, room
changes), class councils and parent-teacher meetings: the [Features](./features#coverage) page maps
it out. New versions are announced in the [news](./news/).

Skolastix is designed for French secondary schools and the French education system (STS-web,
TRMD…), and its guides are in French. The application interface is already available in English
(machine translation, being reviewed).

Are you a school head, a deputy in charge of timetables, a developer, or simply curious? Come and
talk about it on [the forum](https://skolastix.discourse.group/), or follow the code on
[GitHub](https://github.com/Skolastix/skolastix).

</div>
