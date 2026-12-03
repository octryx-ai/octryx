---
title: Policy
---

What applies to agents and model calls in this Workspace, including how sensitive content is handled.

### What you do here
- Read the policies in effect for this Workspace.
- Choose, per kind of sensitive content, what happens when a model call contains it (Workspace admins and owners).
- Choose the languages person names and places are found in.

### Next steps
- [Set the data classification](/chat?area=agents&agents_view=classification)
- [Open content security](/chat?area=admin&tab=contentSecurity)

### Person names and places
- These two kinds are found by named-entity recognition, one model per language. They are offered only where the
  instance loaded a model; otherwise they are not listed.
- Choose the languages first, then an action per kind. Clearing the languages is refused while a kind still acts.
- Cost: about 40 ms per KB of text per language on every platform model call and reply of the Workspace; the
  instance holds about 0.7 GB of memory per process for the models. A text too long or too slow to check in time is
  withheld or refused, never sent unread.
- Coding agents' gateway calls and tool results are not checked for these kinds: their text is mostly code.
