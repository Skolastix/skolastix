---
layout: home

hero:
  name: Skolastix
  text: School management, as free software
  tagline: Its first application, Klepsydrix, builds the yearly timetable of French lower and upper secondary schools (collèges and lycées), from preparing the school year to the printed timetable.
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
  - icon: 🏫
    title: Model the school
    details: Classes, class parts and student groups, teachers, rooms, subjects, equipment, school calendar and time grid — entered by hand or imported from STS-web.
    link: /en/features#model
    linkText: Learn more
  - icon: 📋
    title: Prepare the school year
    details: Curricula (MEF), staffing table (TRMD) and teachers' workloads; courses and groups are generated automatically from the teaching structure.
    link: /en/features#school-year
    linkText: Learn more
  - icon: ⚙️
    title: Schedule courses automatically
    details: A constraint solver written in Rust places the courses, assigns rooms and optimizes the timetable, A/B weeks included — right in the browser.
    link: /en/features#scheduling
    linkText: Learn more
  - icon: 🖱️
    title: Fine-tune by hand
    details: Instant drag and drop on the grid, guided by a heatmap of the time slots; the engine never lets an overlap through.
    link: /en/features#adjusting
    linkText: Learn more
  - icon: 🖨️
    title: Use it every day
    details: Viewer by class, teacher or room, PDF printing, accounts and permissions per school, federated sign-in.
    link: /en/features#daily-use
    linkText: Learn more
  - icon: 🔓
    title: Free and self-hostable
    details: GNU AGPL v3 license. One server for several schools, or a standalone Windows workstation, without administrator rights.
    link: /en/features#free-software
    linkText: Learn more
---

<div class="vp-doc" style="max-width: 1152px; margin: 4rem auto 0; padding: 0 24px;">

<DemoVideo />

## Timetabling that feels like a desktop application

![A class timetable in Klepsydrix](./guide/latest/screenshots/chef_etablissement/timetable-grid.png){.screenshot}

Klepsydrix brings the school's data, the computation and manual adjustments together in a single
interface. The computation runs in a *Web Worker*: the interface never freezes, even during a long
optimization.

## Where does the project stand?

Skolastix is under active development. Klepsydrix, the timetabling application, already covers the
whole yearly cycle; the roadmap then plans the weekly timetable (substitutions, absences), generic
imports and exports, class councils and parent-teacher meetings. New versions are announced in the
[news](./news/).

Skolastix is designed for French secondary schools and the French education system (STS-web,
TRMD…), and its guides are in French. The application interface is already available in English
(machine translation, being reviewed).

Are you a school head, a deputy in charge of timetables, a developer, or simply curious? Come and
talk about it on [the forum](https://skolastix.discourse.group/), or follow the code on
[GitHub](https://github.com/Skolastix/skolastix).

</div>
