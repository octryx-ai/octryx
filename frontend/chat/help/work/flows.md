---
title: Flows
---

A flow is a brief the team gets on a schedule or a change: it reads the Workspace's sources, writes one brief from
them, and can post it to a Teams channel.

### What you do here
- Make a daily brief: pick its sources, when it runs, whether you see it first, and where it is posted.
- Describe a flow in words and check the drafted blocks.
- Edit a flow's blocks in a draft, then publish it.
- Run a flow now, pause it, change when it runs, or remove it. Each flow shows this month's cost.
- Open a run's brief with the items it cites and where it was posted.
- Connect the sources this Workspace's flows may read (Workspace admins), and see the Teams channels they may post to.

### Next steps
- [Open flows](/chat?area=work&work_view=flows)

### Good to know
- A described flow reads only the connected sources; what none of them covers is named instead. You can also start
  with no blocks and add them one by one. Nothing is made until you make it.
- A flow that only reads, writes a brief, asks before going on and posts to your own channel is published by you. Any
  other step, or a post to a teammate's channel, is published by a Workspace admin other than you.
- Every point of a brief names an item that was read; a failed read stops the flow instead of writing from half.
- Customer content (Jira Service Management, ServiceNow, plugin sources) is shown to a person before it is posted.
- To add a Teams channel, write "@Octryx post briefs here" in it; the Octryx bot must be installed in the team and its
  channel bound to this Workspace. The person who writes it owns the channel here.
- Each channel takes data up to a classification level, `internal` at first; a Workspace classified higher, or not
  classified, never posts there.
- The link in a Teams post opens the brief in Octryx and needs a sign-in.

### Start when something changes
A flow's Start can name up to five kinds of change. Each one starts the flow once per change, as its author.

- **Work items**: a new Work item, its status changes, it is assigned, it changes.
- **Octryx itself**: a run fails, a run pauses and waits for someone, a pull request is opened, a check turns red
  (build, pipeline or gate), a session in the pool waits an hour with nobody taking it, every story of an Epic is done.
- **Webhooks of the Workspace**: an alert arrives, a pull request is opened, gets new commits, is merged or is closed
  without merging, a CI build passes or fails, a Jira issue changes. Each is offered only where the Workspace has a
  webhook that sends it (Admin › Webhooks).
- **Connector watchers** and **plugins** switched on in the Workspace add their own changes.
- **Sources**: a new item in a source, or an item in it changes, for a source connected to the Workspace that no Work
  item sync covers (see below).

A change can be narrowed to one source and filtered by kind, status, the status it came from, customer, assignee or
words in its title (what can be filtered depends on the change). **Quiet minutes** (0 to 1440) collect the matching
changes for that long after the first one, then start the flow once for all of them (up to 50 per start).

A flow that starts on a change can read exactly that change: pick **The change that started this flow** as a source.
It is offered, and saved, only for a flow that has a When; its When cannot be removed while a step reads it. A run
that no change started (run by hand or on a schedule) stops there and says so. A flow publishes what its author
can read: items from a trigger are included in the brief and post like any other Gather.

On the flow's row you see the change it last started on, or why it did not start:
- **Not started**: the change was part of a first import, or the flow is still working on that item, or what it wrote
  there has not come back from the next sync yet.
- **Refused**: the flow is paused, its author can no longer run it, a limit was reached, or loop protection stopped it.
- **Waiting**: the quiet window is still open.

### Sources read for changes
A source that cannot tell Octryx about its changes is read for them instead.
- It is read as the flow's author, with that person's access, every 15 minutes (5 to 1440, set for the Workspace by
  its admin through Octryx's API in this version). New items reach only that author's flows.
- The first read only notes where the source stands: what is already there starts nothing. A flow that was paused,
  or no longer names the source, starts again from a new first read.
- More than 50 changes in one read are a bulk edit in the source and start no flow. An item the flow's own run wrote
  never starts it again.
- A source a Work item sync covers is not read: its changes come as Work item changes. A read that would need an
  approval is not made.
- On the flow's row, the item's title is shown to the flow's author only.

### Loop protection
- A flow never starts again in a chain of changes it already started, and at most five flows start one after another
  from one change. The row then reads "loop protection: …".
- A flow that starts again and again on the same item (3 times in 24 hours, or the number set under **Starts on one
  item per day**, up to 100) is paused, and its author gets a notification. Look at what the flow changes on the item,
  then **Resume** it on its row. If it is meant to follow one item closely, raise the number first.
- A Workspace admin can cap a flow's starts per hour (1 to 10000). Without a cap, only the webhook's or watcher's own
  hourly limit applies to changes it brings.
- A change from outside the company (a service desk, a webhook, a plugin) cannot start a flow that posts without an
  approval of the brief: put an approval step between Compose and Post first.
