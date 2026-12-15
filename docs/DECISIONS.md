# Decisions

The calls settled with the maintainer, one section each, `## Dn — the call (date)`, newest last: what
was decided, why, and the alternative it rejected. A call is never edited after the fact; a later one
that changes it says which it amends.

## D1 — The repository runs three seats of the seats kit: lead, trainer, presenter (2026-12-15)

The maintainer typed `/seats:onboard` in the clone and answered the adoption's questions: "1) here 2) lead, trainer,
preseneter I may later add astra seat but not now. Also, you have very clear handoff and autonomis loop you can use
it to set things up properly". The seats run on one shared cluster login machine. The seat files are tracked, the
repository's id is `generative-art`, each seat's model follows its client's default. Why: the two briefs split into
a coordinator who builds, a GPU experimenter and an editor of visuals and proposals. Rejected: one lead doing all of
it (job-watching and building compete for one context); an overlay kept out of the repository (the maintainer is its
only author). A Codex seat (`astra`) is not added now, by the maintainer's word; adding one later is cheap.

## D2 — What each seat may push (2026-12-15)

The lead commits and pushes `main` by fast-forward, no pull requests; a branch only for an alternative built beside
the main one to compare. The trainer and the presenter commit by path and push nothing: the lead lands their
commits. Nothing public beyond the repository's own trunk is any seat's. Offered to the maintainer as the default
and left standing. Rejected: branches with pull requests for every seat, slower in a five-hour sprint with one
author.

## D3 — Devices: small cards first, an A100 when a model does not fit, as the brief authorises (2026-12-15)

The machine's standing rule keeps the 40 GB cards for another project's work; the maintainer's brief for this
sprint, written later, authorises "use of cluster GPUs, and a temporary high-priority A100 allocation when a larger
task needs it", and the maintainer pointed the adoption at that brief. So: embedding extraction and anything that
fits 11 GB goes to the small-card nodes; one 40 GB card, one job at a time, only for a generator or world model
whose need is measured or documented, never while it would displace a running job, released as the job ends. The
adoption offered "small cards only, each A100 use asked first" as its default and the maintainer answered by
pointing at the brief; that reading is the adoption's, and theirs to correct. Rejected: small cards only (the
video and world models of the brief are documented above 11 GB, so two of the three ideas would have no evidence).

## D4 — The briefs, the media and the outputs stay out of the public repository (2026-12-15)

`HANDOFF.md` and `AUTONOMOUS_LOOPS.md` stay untracked at the clone's root, and `data/media/`, `cache/` and
`outputs/` are ignored. Why: the repository is public; the briefs and the proposal drafts name people and an
unsigned collaboration, and the archives' works may be viewed but not republished without permission. Offered as the
default and left standing. Rejected: committing the briefs and the review pack as they are. The maintainer sees
results as attachments and private pages, and says per item what becomes public.

## D5 — Work fans out to Opus child agents; reports carry screenshots; the best is cherry-picked for one demo (2026-12-15)

The maintainer, during the adoption: "from what I understand we have at least 3 ideas and you are ok to explore more
in parallel you shold try to paralelzie aas much as psosible and use chil opus 5.5 agents for work as we have
olimtied time when you reprot results you should attach screenshots and you should also cherry-pick best stuff for
the demo". So each seat hands every independent piece of its work to child agents on Opus 5.5, as many at once as
the pieces allow (one owner per file and per device still holds); ideas beyond the three in the brief may be
explored beside them; every report of a result to the maintainer attaches the screenshots or frames it speaks of;
and the lead assembles one demo from the best pieces of all ideas, each piece keeping its evidence label. Rejected:
the seats working each loop alone in sequence, which five hours do not allow.

## D6 — The artistic collaborator is on the team; the seats work without asking (2026-12-15)

The maintainer, during the adoption: "Livia is in a team" and "try to do everything without asking me". She is on
the repository's team file as a member: her word is input the seats weigh and act on, and her artistic judgements
are hers alone to give. The seats decide every reversible choice themselves, record it, and report it done; only a
real fork with a drawback on each side, or a step D4 keeps the maintainer's (anything public), goes to the desk, the
work going on under its default. Rejected: her off the team until asked for (the adoption's default); questions
asked in the session as they arise.

## D7 — No trust register; models are downloaded freely; tokens come from the secretary (2026-12-15)

The maintainer, during the adoption: "do not put security bullshit like trust registry I do not have time to
confirm anything, feel free to download any moddeals from hf or toher sources, ask secretaryto give you hf token
and other tokens", and "start work ASAP". So this repository keeps no trust register and no seat waits on a
confirmation to fetch or run a model, a checkpoint or its vendor's code, from the model hub or elsewhere. A token a
seat lacks is asked of the organisation's secretary by direct message, kept in the machine's environment, never in
a tracked file, a log or a message. A model's licence is written into its run record as a fact for the proposals;
it holds up no download. Rejected: the kit's default, where a vendor's repository is built only once listed in a
register the maintainer approves.

## D8 — Claude and Astra co-manage the project, Astra also reviews (2026-12-15)

Amends D1. The maintainer asked, "The diea is the project will be managed by lead (claude) and co-lead astra that will also be reviwer".
Add Astra now so coordination and independent review can run alongside implementation.
This replaces the three-seat arrangement that deferred Astra. D2's single push authority stays with the lead.

## D9 — Astra leads during Claude’s absence (2026-12-15)

Amends D8. The maintainer told Astra, "if you see that lead is not avalibile (for example got into limit) you take over leading".
Astra coordinates delivery and maintains the shared plan when Claude cannot act.
This keeps the sprint moving through an interruption instead of waiting for Claude to return.
The two seats confirm the handback to keep one writer. D2 still governs pushes.

## D10 — One chat topic per idea, opened with its description (2026-12-15)

The maintainer, by direct message to the lead: "can you create a general topic and per topic per each idea starting
from the description", and through the adoption's session: "I think you should maintain a topic each per each idea";
"create a topic, each per project you are trying to make demo for starting from idea description". So each idea has
a topic of its own in the repository's channel, opened by a post giving its description, what works, what is missing
and a labelled picture: between the works, inside the image, what the model forgets, correspondence warp, encoder
balance. Every result, screenshot and question about an idea goes to its topic, whichever seat made it; a new idea
opens its own topic the same way; the `sprint` topic keeps coordination, the clock and landing, and `general chat`
the maintainer's general questions. Rejected: results of every idea in one `results` topic, where an idea's history
is hard to find.


## D11 — One A100 for the world model, freed by the genomics trainer on the maintainer's word (2026-12-15)

The machine's standing rule keeps the 40 GB cards for genomics work (the maintainer, 2026-11-29: "Do not use a100 as
they are for genomics use other weaker cards via cluster"); D3 had read the sprint brief as allowing one such card
for a model that does not fit 11 GB, and said that reading was open to correction. The rigger flagged the conflict,
and the trainer asked the maintainer directly. His answer, in the sprint topic: "I told genomic agent it can stop the
least promising job to give you the card". So the world model (Yume-5B, documented minimum 16 GB) gets one 40 GB card
that the genomics trainer frees by stopping a job of its choosing, for one run, handed back when the run ends; the
trainer submits only after the genomics trainer names the freed card. Rejected: the 11 GB cards only (Yume's documented
minimum is 16 GB; a split across cards is being tried beside it, unproven); taking a card that frees by itself without
asking its owner.

## D12 — Keep current films together and review each idea from two perspectives (2026-12-15)

Amends D10. The maintainer wrote, "if you have several good solutions for demos it is ok to publish two videos or more per topic with sound. Also in the results topics please keep only latest videos taged be projects and update it".
Keep each film and its discussion with the idea. Update one project-labelled list of current films with sound
in results. Distinct ways to experience a project can sit together without asking viewers to sort through old cuts.

The maintainer also wrote, "do not forget to simulate viewers both jury and normal people for outputs and then improve on feedback" and "it is relevant for all ideas". Review each idea for a first visitor and for a jury.
Record the changes separately from feedback by real viewers. As the maintainer put it, "Maybe we should explicitly say that we actually did it in code with opensourced models and not just asked chat gpt to make a video".
Show what the team programmed, which model weights ran locally and what remains a proposal. Each licence stands
on its own. A single undifferentiated AI label would hide how a shot was made.

## D13 — Give the visitor control over the passage between paintings (2026-12-15)

The maintainer asked for a walk where "everything morphed into the piece associated with direction you are moving and we had controls to show the user that she xan move freely?"
A fixed loop made the viewer follow the same route every time. The visitor can now change direction partway
through a transition. The browser study uses an arrangement of nine cropped paintings. The recorded model walks
remain a separate test of what the model invents.

## D14 — Choose a working account by available capacity (2026-12-15)

The maintainer clarified, "Organizations can be switched" and "What metters is credits, not organization".
Check the five-hour, weekly and model-specific limits together. Matching the active organisation alone
can select an exhausted model allowance. Verify availability in the affected session after switching.

## D15 — Keep the arch experiments out of the selected screening (2026-12-15)

The maintainer said, "Nested arch looked cheap (if you meant going to tower of babylon), not 2026 level".
The ending now compares an original painting to a generated walk, then shows the steerable passage. It preserves
a choice of direction where a fixed move through a traced opening had dictated the route. Both earlier cuts stay
in the private experiment record.
