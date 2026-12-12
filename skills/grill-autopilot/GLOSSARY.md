# Grill Autopilot

A grill session where one AI asks design questions and another AI answers them on the user's behalf, so the user is only interrupted for an Escalation.

## Language

**Interviewer**:
The AI role that runs grill rounds: it maps the design tree and asks every frontier question with a recommended answer.
_Avoid_: Griller, asker, Agent A

**Proxy**:
The AI role that answers each Interviewer question in place of the user, backed by its own reasoning or evidence rather than echoing the recommendation.
_Avoid_: Answerer, respondent, user proxy, Agent B

**Judge**:
The checks that rule on each Proxy answer: the ledger gate that classifies it, and the Red-team that may overturn a hard-to-reverse decision.
_Avoid_: Reviewer, grader, referee

**Escalation**:
A question the ledger holds for the user. This covers side effects, user-only facts, an explicit `OPEN`, a costly choice with low confidence, two reversals, and a red-team overturn the Proxy could not resolve within the round budget.
_Avoid_: Confirmation, checkpoint, ask

**Assumption**:
A repo-consistent preference the user can overturn, or an incomplete answer marked `UNVERIFIED` after one repair when no Escalation applies.
_Avoid_: Guess, default

**Decision Log**:
The session's closing record of every decision, its reason, evidence, and which entries are Assumptions or Escalations.
_Avoid_: Summary, report

**Pairing**:
The choice of which AI product and account plays the Interviewer and which plays the Proxy for one session.
_Avoid_: Combo, setup

**Watch Page**:
A read-only local page that shows the session as a chat between Interviewer, Proxy and Judge; it reads the run files and never feeds anything back into the session.
_Avoid_: Dashboard, monitor, live view
