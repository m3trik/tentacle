---
paths:
  - "**/README.md"
  - "**/docs/**/*.md"
---
# Docs

How a README, a guide or a reference is written. The goal of each kind, the reasoning and worked examples are DOCS_STANDARD, section Writing (`m3trik/docs/DOCS_STANDARD.md` in the workspace, else https://github.com/m3trik/m3trik/blob/main/docs/DOCS_STANDARD.md). `CHANGELOG.md` and `AGENTS.md` keep their own rules.

- **One reader, one job**: a front-page README is read by peers, by recruiters for pipeline and technical-art roles, and by people adopting the code. Its job is to sell the design choices and novel solutions, each by the better product it makes, then to get an adopter installed and on to a guide. A tool guide shares its panel's help, generated from `HELP_SPEC` and never retyped, and adds the GIF, what sets the tool apart and links; a control is described only by its tooltip, behavior in depth by docstrings, a format by its spec. A reference is complete and exact. Contributor rules and plans belong in none of them.
- **The concept first**: before any prose, state in a few sentences who the tool is for, the work it replaces, what it does at each stage and which part of its design matters most. Take it from the concept of record (the opening of its design note). With none, draft it: for a pitch (a front-page README, a showcase or demo page) have the maintainer confirm it before writing; for a guide or a reference, write from it and put it at the top of your reply to be corrected. Record what is confirmed. A page written from guides alone is a feature list.
- **Understand before describing**: write an entry from the tool, never from its name or the entry it replaces. Read its design note, its format's spec and the rules beside its code, then its guide, its class docstring, its test names, its CHANGELOG entries and its panel's help text. An entry says what the tool is, why it is needed and what makes it novel; if you cannot name in one sentence the problem it solves that a stock tool does not, keep reading or leave it out.
- **The swap test**: a sentence as true of the host's built-in, or of any tool of the kind, is table stakes. Cut it and say what this one does that they do not.
- **Sell the choice by what it buys**: what sets a tool apart is a decision: what was chosen, over what, and what the user gets for it. Show the elegant solution, the one mechanism that removes a class of problem. A choice whose consequence no reader would feel is internals: leave it out, and name an internal class only as something to call.
- **Outcome, then one checkable specific**: what the user gets, then the detail that makes it believable (a case it handles, a rule a test holds, a measured number).
- **Be picky**: there is more here than a page can hold, so space goes only to what is interesting or important to those readers. Highlights are a ranking, ended where entries stop being unusual, never holding what a user could write in ten lines. What an adopter needs but nobody admires (the package map, optional dependencies) is brief, folded away or linked.
- **Verify as you write**: every name, default, menu path and count against the code; a convention in an `AGENTS.md` is a target, not behavior. State a count once, where the page lists what it counts; elsewhere round it or drop it. Examples run as written.
- **No placeholders, no filler**: no `TBD` cell, no row that restates its name, no "seamless", "powerful", "robust" or "just works", no parentheses inside parentheses. Plain statements, one idea to a sentence. The codebase is "the ecosystem" or "the workspace": `m3trik` is the account, and names only its repo, its URLs and the identifiers that carry it.
- **Placing a doc**: extend the doc that owns the topic before adding one; a new doc is linked from its repo's docs hub.
