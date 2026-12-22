---
title: Try it
description: Try Skolastix online, or install it on your computer with the demo data.
---

# Try Skolastix

## The online demo

A demo instance, filled with a complete fictional school, is being prepared. Its opening will be
announced in the [news](./news/) and on [the forum](https://skolastix.discourse.group/).

## Install it on your computer

In the meantime, the simplest way is to install Skolastix on a Linux or macOS machine (or on Windows
through WSL2) with the same demo data:

```bash
git clone https://github.com/Skolastix/skolastix.git
cd skolastix
./install.sh
backend/.venv/bin/python -m backend.app.demo.init_demo
./start_services.sh start
```

Then open <http://localhost:3000> and sign in with the demo account: username
`demo@skolastix.app`, password `Demo1234!`.

`install.sh` installs the dependencies (system packages, Rust, Python, Node.js) and compiles the
solver and the interface; allow several minutes the first time. The
[super-administrator guide](./guide/latest/super-administrator-guide#2-installation-et-démarrage) (in
French) details the prerequisites, the ports, and how to install on a real server.

## Going further

- The [school head guide](./guide/latest/school-head-guide) (in French) walks step by step through
  building a timetable, from an empty database to the published timetable.
- A question, a problem, an idea? [The forum](https://skolastix.discourse.group/) is there for that.
