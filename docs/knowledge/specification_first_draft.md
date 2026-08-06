# Business Turnaround Engine (BTE)

## Specification & Mega-Epic

v0.1 — February 10, 2026

---

## 1. Executive Summary

The Business Turnaround Engine is an LLM-native system that takes a capable but stalled operator — someone with production capacity and no demand — and systematically moves them toward product-market fit. It replaces the traditional "hire a consultant, get a slide deck, figure the rest out yourself" turnaround model with an interconnected set of tools that continuously discover opportunities, test demand, produce prototypes, connect with buyers, and learn from every iteration.

The system was derived from first-principles diagnosis of a real stall: a software developer with a validated, high-throughput LLM coding pipeline, concurrent agent orchestration tooling, and zero customers. Tracing the bottleneck through every layer — from ticket generation to epic creation to strategic input to customer signal to product-market fit — revealed that the root cause was not capability, process, or tooling. It was the absence of a systematic demand-side operation.

The diagnosis also revealed that every layer of the demand problem is amenable to LLM-native automation, provided a human remains in the loop at the two points where judgment is irreplaceable: deciding which experiments to pursue, and evaluating whether signal is real.

The BTE is not a SaaS dashboard. It is not a CRM. It is not a marketing automation platform. It is a **closed-loop system that discovers what to build, tests whether anyone wants it, builds it, puts it in front of people, measures their reaction, and makes recommendations about what to do next.** The human operator provides domain expertise, taste, and final judgment calls. The system does everything else.

### Core Thesis

> Capable operators don't fail because they can't produce. They fail because the demand side of their business operates at 2019 speed while their production capacity has leapt ahead. The BTE brings demand-side operations to parity with modern production capacity by applying the same LLM-native automation philosophy that already transformed the supply side.

### Design Philosophy

Every module follows the same pattern that produced the coding pipeline, Lisa, and moron:

- **LLM-native from the ground up.** Not AI bolted onto existing workflows. The LLM is the primary operator, not an assistant.
- **Prompt in, professional output out.** Each module takes structured input and produces a complete deliverable.
- **Human at the judgment layer only.** The operator makes decisions. The system does production work.
- **Zero marginal cost.** No per-unit pricing, no expensive tool dependencies, no team overhead.
- **Improves automatically with model improvements.** Every module consumes LLM output. Better models mean better output without touching the system.
- **Own every layer.** No critical dependency on a vendor who can raise prices, change terms, or disappear.

---

## 2. The Problem

### 2.1 Who This Is For

**The Stalled Operator.** A person or small team with real, validated production capability and insufficient demand to sustain the business. Characteristics:

- **They can make things.** Software, video, design, fabrication, content, consulting deliverables — the specific domain varies. The production side works.
- **They can't sell things.** Not because they're lazy or incompetent, but because demand generation is a fundamentally different skill set that they haven't developed, and the tools/processes for it haven't kept pace with their production improvements.
- **They're being commoditized.** Their production advantage is eroding as tools (LLMs, automation, offshore labor) make their output easier for others to replicate. The clock is ticking.
- **They've tried the obvious things.** Freelance platforms (race to the bottom). Networking (unscalable). Content marketing (another full-time job). Cold outreach (soul-crushing and low-conversion). Each approach either doesn't scale, doesn't match their strengths, or produces negative-margin work.
- **They know what they're good at but can't articulate it in market terms.** The legibility problem — their capability is real but doesn't map to how buyers make purchasing decisions.

### 2.2 The Dependency Chain

Through first-principles analysis, the demand problem decomposes into a dependency chain. Each node must be addressed in order:

```
Revenue
  ↑ requires
Paying customers
  ↑ requires
Product-market fit
  ↑ requires
Product with users providing signal
  ↑ requires
Correctly identified pain point in a viable niche
  ↑ requires
Validated demand (not assumed demand)
  ↑ requires
Cheap, fast demand testing
  ↑ requires
Domain candidates worth testing
  ↑ requires
Systematic discovery of painful, expensive workflows
  ↑ requires
Intelligence infrastructure (does not exist for most operators)
```

Most stalled operators are trying to solve nodes in the middle of this chain (build a product, find customers) without having solved the nodes below (identify viable domains, validate demand). The BTE builds from the bottom up.

### 2.3 Why Existing Solutions Fail

**Business consultants** produce diagnosis and strategy decks. The operator then has to execute the strategy themselves, which is the part they couldn't do in the first place. High cost, low follow-through.

**Accelerators/incubators** work for startups with venture-scale ambitions. Most stalled operators aren't building the next unicorn. They need sustainable revenue from a niche, not a pitch deck for investors.

**Marketing agencies** can generate leads but can't help you figure out what to sell. They optimize the funnel. They don't tell you what to put in the funnel.

**CRM/sales tools** (HubSpot, Salesforce, etc.) manage existing pipelines. They don't generate pipeline from zero. A CRM with no contacts is just an empty database.

**AI marketing tools** produce content — social posts, email sequences, ad copy. Content for what? Selling what? To whom? They optimize a message without questioning whether the message is worth sending.

**Freelance platforms** aggregate demand but commoditize supply. The operator competes on price, not capability. Race to the bottom.

None of these address the root problem: the operator doesn't know what to sell, to whom, at what price, through what channel. The BTE does.

### 2.4 Key Insight: The Demand Side Is Automatable

The conventional wisdom is that demand generation is inherently human — relationships, sales instincts, market intuition. The BTE's thesis is that this is only partially true. The demand process decomposes into:

- **Discovery** — finding where pain exists (automatable via LLM + web scraping)
- **Validation** — testing whether pain is real and monetizable (automatable via MVE generation)
- **Translation** — converting capability into buyer language (automatable via LLM)
- **Connection** — finding and reaching the right people (partially automatable)
- **Evaluation** — reading signal from noisy feedback (automatable via LLM)
- **Decision** — choosing what to pursue and what to kill (human judgment, not automatable)

The BTE automates everything except decision. The human's role compresses to the judgment layer — the same pattern that works for LLM-augmented coding, video production, and every other domain where the philosophy has been applied.

---

## 3. System Architecture

### 3.1 Overview

The BTE consists of ten interconnected modules organized in four layers. Each module is an independent subsystem that communicates with others through structured data interfaces. The system forms a closed loop: outputs from later stages feed back into earlier stages, enabling continuous learning and refinement.

```
┌─────────────────────────────────────────────────────────────────┐
│                        THE LOOP                                  │
│                                                                  │
│    DISCOVER → EVALUATE → BUILD → SHOW → LEARN → DECIDE          │
│        ↑                                           |             │
│        └───────────────────────────────────────────┘             │
│                                                                  │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ LAYER 1: INTELLIGENCE                                       │ │
│  │   1A. Workflow Miner                                        │ │
│  │   1B. Customer Discovery Engine                             │ │
│  └─────────────────────────────────────────────────────────────┘ │
│                          ↓                                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ LAYER 2: EXPERIMENTATION                                    │ │
│  │   2A. Minimum Viable Experiment Generator                   │ │
│  │   2B. Experiment Factory                                    │ │
│  │   2C. Signal Evaluator (central nervous system)             │ │
│  └─────────────────────────────────────────────────────────────┘ │
│                          ↓                                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ LAYER 3: CONNECTION                                         │ │
│  │   3A. Domain Translator                                     │ │
│  │   3B. Partnership Matchmaker                                │ │
│  │   3C. Exposure Scheduler                                    │ │
│  └─────────────────────────────────────────────────────────────┘ │
│                          ↓                                       │
│  ┌─────────────────────────────────────────────────────────────┐ │
│  │ LAYER 4: METABOLISM                                         │ │
│  │   4A. Portfolio Manager                                     │ │
│  │   4B. Auto-Documentarian                                    │ │
│  └─────────────────────────────────────────────────────────────┘ │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Data Flow Summary

```
Workflow Miner ──→ Customer Discovery Engine ──→ MVE Generator ──→ Signal Evaluator
      ↑                                                                    │
      │                                                              ┌─────┴─────┐
      │                                                              │           │
      │                                                         (validate)  (reject)
      │                                                              │           │
      │                                                    Experiment Factory    │
      │                                                         │               │
      │                                                    Domain Translator     │
      │                                                    │            │       │
      │                                          Partnership    Exposure        │
      │                                          Matchmaker     Scheduler       │
      │                                                    │            │       │
      │                                                    └─────┬──────┘       │
      │                                                          │              │
      │                                                   Signal Evaluator      │
      │                                                          │              │
      │                                                   Portfolio Manager ────┘
      │                                                     │          │
      │                                              (invest)     (kill)
      │                                                  │           │
      │                                          back to Experiment  │
      │                                          Factory             │
      │                                                              │
      └──────────── (domain constraints + learnings) ────────────────┘
      
Auto-Documentarian watches everything, feeds social proof back to Domain Translator
and pattern data back to Workflow Miner
```

---

## 4. Module Specifications

### 4.1 Module 1A: Workflow Miner

#### Purpose
Continuously scan the landscape for industries and roles where expensive manual production processes could be collapsed into LLM-native pipelines. The prospecting arm of the system.

#### The Problem It Solves
The operator doesn't know where to look. There are thousands of industries, each with dozens of workflows. Manually surveying them is impossible. The Workflow Miner automates the first pass, surfacing candidates that match the operator's capability profile.

#### Inputs
- **Operator capability profile** — what can this person/team actually produce? Software, video, design, data analysis, content, physical goods? What tools do they have? What's their cost structure?
- **Domain kill list** — domains previously explored and killed, with reasons (from Portfolio Manager)
- **Success/failure patterns** — what characteristics of previous domains predicted good or bad outcomes (from Auto-Documentarian)
- **Industry data sources** — job postings (Indeed, LinkedIn, Glassdoor), freelancer listings (Upwork, Fiverr, 99designs), SaaS pricing pages, industry forums, Reddit, trade publications, Bureau of Labor Statistics occupational data

#### Processing
- Scrape and ingest data from configured sources on a recurring schedule
- LLM analyzes each data source for signals of expensive, manual, repetitive production work
- Cross-reference against operator capability profile: could this operator serve this need?
- Filter against domain kill list
- Score candidates on: pain intensity (how much do they complain?), market size (how many people have this problem?), willingness to pay (are they already paying for bad solutions?), capability match (how well does the operator's stack serve this?), competition density (how crowded is the solution space?)
- Rank and surface top candidates

#### Outputs
- **Domain candidate reports** — each candidate includes: industry/role, specific workflow identified, evidence (quotes, listings, pricing data), estimated pain intensity, estimated market size, capability match score, competition assessment
- Candidates fed into Customer Discovery Engine for deep-dive

#### Key Design Decisions
- **Breadth over depth.** The Miner's job is to surface candidates, not to validate them. Validation is the Discovery Engine's job. The Miner should err on the side of surfacing too many candidates rather than too few.
- **Capability-anchored.** Every candidate must map to something the operator can actually deliver. A brilliant opportunity that requires capabilities the operator doesn't have is not a candidate.
- **Continuously running.** Not a one-time scan. The landscape changes. New pain points emerge. The Miner should resurface periodically with fresh candidates.

#### Operator Interaction
Minimal. The operator configures their capability profile and data sources initially, then reviews surfaced candidates periodically. The main interaction is with the downstream Discovery Engine — the operator picks which candidates to deep-dive.

#### Technical Considerations
- Web scraping infrastructure (respecting robots.txt and rate limits)
- LLM context management for processing large volumes of unstructured text
- Structured output format for candidate reports (JSON schema for interoperability with other modules)
- Scheduled execution (daily/weekly depending on source type)
- Deduplication across sources and over time

---

### 4.2 Module 1B: Customer Discovery Engine

#### Purpose
Take a domain candidate from the Workflow Miner and conduct deep, structured customer discovery. Understand the specific pain, who feels it most acutely, how they currently cope, and what they'd pay for a solution.

#### The Problem It Solves
The operator knows a domain might be interesting but doesn't know enough to decide whether to build anything. Traditional customer discovery requires dozens of interviews over weeks. The Discovery Engine does the research phase at LLM speed, producing structured insights the operator can evaluate in minutes.

#### Inputs
- **Domain candidate** from Workflow Miner (industry, role, workflow)
- **Deep data sources** — industry-specific subreddits, forums (e.g., r/photography, Bogleheads, StackExchange communities), Facebook groups, Quora, industry Slack/Discord communities, review sites (G2, Capterra, Trustpilot), YouTube comment sections on relevant tutorials, Twitter/X threads, niche blogs and their comment sections

#### Processing
- Take the domain candidate and generate targeted search queries for each data source
- Ingest and analyze large volumes of community discussion
- Extract and cluster complaint patterns:
  - What specific tasks do people describe as painful, slow, or expensive?
  - What language do they use to describe the pain? (This feeds Domain Translator later)
  - What existing solutions have they tried? What's wrong with those solutions?
  - How much are they currently paying (in money or time)?
  - What would "solved" look like from their perspective?
- Identify user personas — who within the industry feels this pain most? What's their role, budget authority, technical sophistication?
- Estimate willingness to pay based on: current spend on alternatives, language intensity around the problem, evidence of failed DIY attempts
- Identify potential channels — where do these people congregate? How do they find new tools? Who do they trust?

#### Outputs
- **Pain point report** — ranked list of specific pain points with:
  - Description in the user's own language
  - Frequency (how often mentioned across sources)
  - Intensity (strength of language, evidence of failed workarounds)
  - Current solutions and their shortcomings
  - Estimated willingness to pay
  - User persona most affected
  - Channel recommendations (where to reach them)
  - Supporting evidence (direct quotes with source links)
- **Baseline scores** fed into Signal Evaluator
- **Top pain points** fed into MVE Generator

#### Key Design Decisions
- **User's language, not operator's language.** The report should capture how the target user describes their problem, not how the operator would describe it. This raw language is critical for Domain Translator downstream.
- **Evidence-based, not speculative.** Every claim should be traceable to source material. The LLM should flag when it's extrapolating versus quoting.
- **Persona-specific.** "Photographers" is too broad. "Wedding photographers running a solo business who currently spend 3+ hours per event on culling and editing" is actionable. The Discovery Engine should produce personas at this specificity.

#### Operator Interaction
The operator selects which domain candidates to deep-dive (judgment call). They review the pain point report and decide which pain points are worth testing (judgment call). They may also inject domain knowledge — "I happen to know that this industry also has problem X" — which the engine incorporates.

#### Technical Considerations
- Respectful scraping of community forums (rate limiting, no account impersonation)
- LLM handling of large text volumes (chunking, summarization, then analysis)
- Cross-referencing across sources to validate patterns (a complaint on Reddit and G2 is stronger than Reddit alone)
- Structured output schema compatible with Signal Evaluator and MVE Generator
- Caching and incremental updates (don't re-scrape everything on each run)

---

### 4.3 Module 2A: Minimum Viable Experiment Generator

#### Purpose
Produce the cheapest possible test of demand for a validated pain point. Not a prototype. Not a product. A test that answers one question: "Would anyone actually want this?"

#### The Problem It Solves
The operator's instinct is to build. Building is expensive even when it's fast. The MVE Generator forces a demand test before any code is written, preventing the accumulation of "technically functional things nobody asked for."

#### Inputs
- **Pain point** from Customer Discovery Engine (description, user language, persona, channel recommendations)
- **Operator capability profile** (what could they actually build to solve this?)
- **Moron** (for explainer video generation — if available; degrades gracefully without it)

#### Processing
- Generate a value proposition statement: "For [persona] who [pain], [product name] [solution] unlike [current alternative]"
- Generate a landing page:
  - Headline in the user's language (from Discovery Engine)
  - 3-4 pain points acknowledged
  - Solution description (capabilities-focused, not features-focused)
  - Explainer video (generated by moron if available, placeholder if not)
  - Call to action: waitlist signup, "tell me more" form, or calendar booking link
  - No fake features. No vaporware. Honest framing: "We're exploring building this. Interested?"
- Generate lightweight ad copy or social post copy for the channels identified by Discovery Engine
- Generate outreach templates if the channel is direct (email, DM)

#### Outputs
- **Landing page** (deployable static site)
- **Explainer video script** (or finished video if moron is available)
- **Channel-specific copy** (ad copy, social posts, outreach templates)
- **Tracking setup** (what to measure: visits, signup rate, video completion, form submissions)
- Results fed into Signal Evaluator once the MVE is live

#### Key Design Decisions
- **Speed over polish.** The MVE should be producible in hours, not days. It exists to test demand, not to impress. Good enough is the standard.
- **Honest framing.** The MVE never promises a product that doesn't exist. It tests interest in a concept. "We're building X. Want early access?" not "Sign up for X today!"
- **One pain point per MVE.** Don't bundle. Test one proposition at a time so signal is clean.
- **Deployment included.** The MVE isn't useful sitting on localhost. The generator should produce something deployable (static site on Vercel/Netlify/Cloudflare Pages, or equivalent).

#### Operator Interaction
The operator reviews the generated MVE before it goes live (judgment call — does this accurately represent what I could build? Is the framing honest?). The operator may also choose the deployment channel. After launch, the operator's job is to drive initial traffic via the channels recommended by Discovery Engine.

#### Technical Considerations
- Static site generation (HTML/CSS/JS, no backend required)
- Integration with moron for video generation (optional dependency)
- Analytics integration (simple — page views, signup conversions, video engagement)
- Template system for rapid generation across different domains
- Deployment automation (CLI push to hosting provider)

---

### 4.4 Module 2B: Experiment Factory

#### Purpose
Take a pain point that passed MVE validation and build a real, functional prototype. This is where the operator's production capability engages.

#### The Problem It Solves
The MVE proved demand exists. Now something real needs to be built, fast enough to maintain momentum with interested users. The Experiment Factory bridges the gap between "people said they want this" and "here's a working version."

#### Inputs
- **Validated pain point** with positive MVE signal (from Signal Evaluator threshold crossing)
- **User feedback from MVE** (form responses, signup comments, any qualitative data)
- **Domain context** from Customer Discovery Engine
- **Operator's production tools** (coding pipeline, Lisa, moron, or whatever the operator's equivalent stack is)

#### Processing
- Generate a prototype specification:
  - Core user flow (the minimum path that demonstrates value)
  - Out of scope (explicitly — what this prototype does NOT do)
  - Acceptance criteria (how do we know it works?)
  - Technical approach (what tools/stack to use)
  - Estimated build time
- On operator approval, execute the build via the operator's production pipeline
- Generate demo materials:
  - Updated moron explainer video showing the real product
  - Screenshot walkthrough
  - Updated landing page with actual functionality or demo access
- Set up feedback collection (usage analytics, feedback forms, direct user contact channels)

#### Outputs
- **Prototype spec** (human-reviewed before build)
- **Working prototype** (built by operator's pipeline)
- **Demo materials** (video, screenshots, updated landing page)
- **Feedback infrastructure** (analytics + collection mechanisms)
- Materials fed into Auto-Documentarian and Domain Translator

#### Key Design Decisions
- **Human gate on the spec.** This is one of the two operator chokepoints. The spec must be reviewed because this is where production resources get committed. Bad specs waste pipeline capacity.
- **Minimum viable, not minimum lovable.** The prototype proves the concept works. It doesn't need to be polished. The next iteration handles that, informed by user feedback.
- **Feedback built in from day one.** The prototype's purpose is to generate signal, not just to exist. Every prototype ships with a way to collect reactions.
- **Operator-agnostic production.** The Experiment Factory generates specs and manages the process. The actual building is done by whatever the operator uses. For a software developer, that's a coding pipeline. For a designer, that's their design tools. The Factory is the orchestration layer, not the production layer.

#### Operator Interaction
The operator reviews and approves the prototype spec (judgment call). The operator may also direct the build if their production process requires hands-on involvement. After the prototype ships, the operator may do direct user demos (the hackathon effect — showing beats telling).

#### Technical Considerations
- Spec generation templated but customizable per domain
- Integration with operator's build tools (API or structured output that feeds into their workflow)
- Demo material generation (moron integration for video, screenshot automation)
- Feedback collection setup (analytics snippet, feedback widget, or simple form)
- Versioning — prototypes will iterate. Track which version users are reacting to.

---

### 4.5 Module 2C: Signal Evaluator

#### Purpose
The central nervous system of the BTE. Maintains a single, scored ranking of all active experiments across all domains. Turns noisy, multi-source feedback into structured, actionable assessments.

#### The Problem It Solves
Signal comes from everywhere — MVE signups, prototype usage, conversation notes, email replies, social media reactions, analytics data. Without a structured evaluator, the operator is drowning in unstructured information and making gut decisions. The Signal Evaluator replaces gut feel with evidence-based scoring.

#### Inputs (from every other module)
- **MVE data** — page views, signup rates, video completion rates, form submissions
- **Prototype data** — usage analytics, feature engagement, session duration, drop-off points
- **Outreach data** — email open rates, reply rates, meeting bookings, response sentiment (from Exposure Scheduler)
- **Conversation notes** — meeting summaries, user feedback emails, support requests (manual input or from integrated channels)
- **Partnership signals** — who's interested, who's engaged, who's gone cold (from Partnership Matchmaker)
- **Discovery baselines** — initial pain intensity and market size estimates (from Customer Discovery Engine)
- **Operator annotations** — manual signal that the operator notices and wants to record

#### Processing
- Normalize signals across different data types into comparable scores
- For each active experiment, maintain a composite score based on weighted signals:
  - **Demand signal** — are people signing up, responding, showing interest?
  - **Engagement signal** — are people who try it actually using it? Coming back?
  - **Willingness to pay signal** — has anyone offered money? Asked about pricing? Compared to paid alternatives?
  - **Organic growth signal** — are users telling others? Unprompted referrals?
  - **Effort signal** — how much operator time is this experiment consuming relative to signal generated?
- Track signal trajectory over time (improving, flat, declining)
- Generate threshold alerts:
  - MVE → Prototype threshold: "Signup rate above X% and qualitative feedback mentions willingness to pay"
  - Prototype → Product threshold: "Recurring usage, payment offers, organic referrals"
  - Kill threshold: "Below minimum signal after N days/weeks"
- Produce structured assessments per experiment:
  - What's working (with evidence)
  - What's not working (with evidence)
  - What users are asking for that wasn't anticipated
  - Unprompted quotes that reveal unmet needs
  - Comparison to other active experiments

#### Outputs
- **Experiment scoreboard** — ranked list of all active experiments with composite scores and trajectories
- **Threshold alerts** — fed into Experiment Factory (when MVE validates) or Portfolio Manager (when kill criteria met)
- **Structured assessments** — fed into Portfolio Manager for weekly review
- **Actionable signal highlights** — "Three users asked for X unprompted" / "Two users stopped at the same step" / "One user offered to pay for Y"

#### Key Design Decisions
- **Evidence over intuition.** Every score is traceable to specific data points. No vibes-based assessment. The operator can drill into why any experiment scored the way it did.
- **Configurable thresholds.** Different operators, different domains, different risk tolerances. The thresholds should be adjustable, with sensible defaults.
- **Trajectory matters more than absolute score.** An experiment with a low score but an upward trend is more interesting than one with a medium score that's flat.
- **Kill criteria are set at experiment inception.** When an experiment starts, the operator defines what "failure" looks like. The Signal Evaluator enforces those criteria dispassionately. This prevents emotional attachment to failing experiments.

#### Operator Interaction
The operator reviews the scoreboard and assessments (weekly via Portfolio Manager). The operator can add manual annotations — signal they observed that isn't captured by automated collection. The operator sets and adjusts thresholds.

#### Technical Considerations
- Unified data ingestion layer (adapters for different signal sources: analytics APIs, email tracking, form submissions, manual input)
- Time-series storage for trajectory tracking
- Configurable scoring weights and thresholds
- Dashboard or report generation for human review
- Export format compatible with Portfolio Manager

---

### 4.6 Module 3A: Domain Translator

#### Purpose
Take the operator's capability and a specific experiment's outputs and rewrite everything in the target industry's language. Solve the legibility problem at scale.

#### The Problem It Solves
The operator describes what they do in their own terms. The buyer thinks in their own terms. These rarely overlap. "I run concurrent LLM coding agents" means nothing to a landscape architect. "Your design goes from concept to 3D walkthrough in 48 hours instead of 3 weeks" means everything. The Domain Translator bridges this gap automatically.

#### Inputs
- **Working prototype and demo materials** from Experiment Factory
- **Social proof and case studies** from Auto-Documentarian
- **User language patterns** from Customer Discovery Engine (how the target persona actually talks about their problems)
- **Operator capability description** (what they can do, technically)

#### Processing
- Map operator capabilities to user outcomes: "concurrent coding agents" → "faster delivery"
- Generate industry-specific pitch materials:
  - One-liner value proposition
  - 30-second elevator pitch
  - Email outreach copy
  - Social media post copy
  - Detailed capability overview in buyer's language
  - Comparison to alternatives the buyer currently uses
  - ROI framing: "You currently spend X hours / $Y on Z. This reduces it to A hours / $B."
- Incorporate social proof where available: "We helped [similar persona] achieve [specific outcome]"
- Generate multiple variants for A/B testing via Exposure Scheduler

#### Outputs
- **Pitch material package** per experiment per domain:
  - Value proposition statement
  - Elevator pitch script
  - Outreach email templates (multiple variants)
  - Social media copy (platform-specific)
  - One-page capability overview
  - ROI calculator/framing
- Materials fed into Exposure Scheduler and Partnership Matchmaker

#### Key Design Decisions
- **Buyer's language, always.** Never use the operator's technical terminology in buyer-facing materials unless the buyer is technical. The Discovery Engine captured how users talk — use that.
- **Specific, not generic.** "Save time on your workflow" is useless. "Cut your listing photo editing from 3 hours to 15 minutes" is specific. Always use numbers, roles, and concrete tasks.
- **Honest framing.** Never promise what the prototype can't deliver. Overpromising destroys trust and generates bad signal.
- **Living document.** Materials update as the prototype evolves and new social proof becomes available.

#### Operator Interaction
Light touch. The operator reviews pitch materials for accuracy and tone before they go into circulation. May inject domain-specific nuance the LLM missed.

#### Technical Considerations
- Template system with domain-specific slots
- Integration with Discovery Engine for language patterns
- Integration with Auto-Documentarian for social proof injection
- Version tracking (materials evolve with the experiment)
- Multi-format output (email, social, print, slide deck)

---

### 4.7 Module 3B: Partnership Matchmaker

#### Purpose
Cross-reference the operator's network against active experiments. Turn generic contacts into targeted, purposeful relationships.

#### The Problem It Solves
The operator meets people but doesn't systematically connect those contacts to business opportunities. A conversation at a meetup goes nowhere because neither party realizes the other has something they need. The Matchmaker makes those connections visible.

#### Inputs
- **Contact database** — people the operator knows or has met. Sources: LinkedIn connections, event attendees, class cohorts, email contacts, conversation notes
- **Contact profiles** — for each contact: role, industry, stated interests/problems, past interactions, domain expertise
- **Active experiment rankings** from Signal Evaluator
- **Domain context** from Customer Discovery Engine (what personas are relevant to each experiment)

#### Processing
- Profile each contact against experiment personas: does this person match the target user? Do they have access to target users? Do they have domain expertise relevant to an experiment?
- Score matches on: persona alignment, potential as user/customer, potential as domain expert/advisor, potential as distribution channel, potential as co-builder/partner
- For each high-scoring match, generate a specific outreach rationale: "This person's background in [X] aligns with experiment [Y] which is currently showing [Z] signal. Suggested approach: [specific reason to reach out]"
- Track relationship state over time: new contact, initial outreach, engaged, warm, cold, converted
- Detect network gaps: "Experiment Y has no contacts matching the target persona. Consider attending [type of event] or joining [type of community]."

#### Outputs
- **Match recommendations** — prioritized list of contacts matched to experiments, with specific outreach rationale
- **Network gap analysis** — where the operator needs to build connections for specific experiments
- **Outreach suggestions** fed into Exposure Scheduler
- **Relationship status updates** fed into Signal Evaluator as traction signals

#### Key Design Decisions
- **Specific reasons, not generic networking.** Every outreach suggestion includes a concrete reason: "Share the prototype with them because..." This reduces the social cost of reaching out.
- **Respect relationships.** The system tracks interaction frequency and avoids recommending outreach to the same person too often. Don't turn contacts into targets.
- **Network building, not just network mining.** The gap analysis tells the operator where they need new connections, not just how to exploit existing ones.
- **Privacy-conscious.** Contact data stays local. No uploading contact lists to third-party services.

#### Operator Interaction
The operator reviews match recommendations and decides who to reach out to (judgment call). The operator inputs conversation notes after interactions. The operator decides which gap-filling activities to pursue.

#### Technical Considerations
- Contact data ingestion (LinkedIn export, CSV import, manual entry, email parsing)
- Profile enrichment (LLM analysis of available public information)
- Match scoring algorithm (configurable weights)
- Interaction tracking (manual logging or integration with email/calendar)
- Local-first data storage (privacy)

---

### 4.8 Module 3C: Exposure Scheduler

#### Purpose
Manage all outreach as a systematic pipeline. Transform human contact from a high-activation-energy choice into a scheduled, low-friction default.

#### The Problem It Solves
The operator knows they should reach out to people. They don't because it's emotionally costly (rejection sensitivity), logistically overhead-heavy (drafting messages, tracking responses, following up), and easy to deprioritize compared to production work. The Exposure Scheduler makes outreach mechanical.

#### Inputs
- **Pitch materials** from Domain Translator (templates, value props, copy)
- **Outreach targets** from Partnership Matchmaker (who to contact, why, with what message)
- **Operator calendar and availability** (when can they take meetings?)
- **Response data** from previous outreach (opens, replies, meetings, silence)

#### Processing
- Generate outreach sequences per target:
  - Initial message (customized from Domain Translator templates + Partnership Matchmaker context)
  - Follow-up cadence (if no response: follow-up at day 3, day 7, then close)
  - Meeting prep materials (if meeting booked: briefing on the contact, relevant experiment data, talking points)
- Schedule outreach according to operator preferences (e.g., "outreach block: Tuesday and Thursday mornings")
- Draft all messages for operator review and approval before sending
- Track all interactions:
  - Sent / opened / replied / meeting booked / converted / declined / no response
  - Sentiment of replies
  - Content of responses (fed into Signal Evaluator)
- Generate weekly outreach summary: what went out, what came back, what's pending

#### Outputs
- **Drafted outreach messages** (human-approved before sending)
- **Outreach schedule** with reminders
- **Meeting prep materials**
- **Follow-up queue**
- **Interaction tracking data** fed into Signal Evaluator
- **Weekly outreach summary**

#### Key Design Decisions
- **Human approves every send.** The system drafts and schedules. The operator clicks send. No automated outreach without human review. This maintains authenticity and prevents reputation damage.
- **Outreach as habit, not heroics.** The system presents a daily or twice-weekly "outreach block" with pre-drafted messages ready to review and send. The activation energy is "read and approve" not "decide who to contact, figure out what to say, draft a message, send it."
- **Graceful closure.** If someone doesn't respond after the sequence, they go to a "revisit later" list, not a "keep hammering" list. Respect silence.
- **Integrated with rest of system.** Responses are signal. A reply saying "we actually need X more than Y" is immediately useful data for Signal Evaluator and may redirect the experiment.

#### Operator Interaction
Daily/weekly: review and approve drafted outreach. Log conversation notes after meetings. Review weekly summary.

#### Technical Considerations
- Message drafting (LLM with templates + context from other modules)
- Scheduling system (calendar integration or standalone schedule)
- Tracking (email open/reply tracking if using email; manual logging for DMs, calls, in-person)
- CRM-lite data store (contacts, interactions, status)
- Integration with email client (or standalone with copy-paste workflow)
- Privacy: no automated sending without explicit operator action

---

### 4.9 Module 4A: Portfolio Manager

#### Purpose
Weekly cold assessment of every active experiment. The dispassionate advisor that prevents emotional attachment to failing bets and ensures resources flow to the highest-signal opportunities.

#### The Problem It Solves
Operators fall in love with their ideas. They invest months in things that aren't working because each individual day feels productive. The Portfolio Manager enforces discipline by comparing every experiment against its own success criteria and against all other active experiments.

#### Inputs
- **Signal Evaluator scores and assessments** for all active experiments
- **Kill criteria** set at each experiment's inception
- **Resource allocation** — how much operator time each experiment is consuming
- **Discovery pipeline** — how many new candidates are waiting to be tested
- **Historical data** — outcomes of previous experiments (from Auto-Documentarian)

#### Processing
- For each active experiment, generate a recommendation:
  - **Double down** — signal is strong and improving. Invest more resources. Move to next stage.
  - **Continue** — signal is present but early. Maintain current investment. Set next review checkpoint.
  - **Pivot** — signal is mixed. Specific aspect is working but overall direction isn't. Suggest a pivot with rationale.
  - **Kill** — signal is below kill criteria threshold. Free up resources. Capture learnings.
- For the portfolio as a whole:
  - Are we over-invested in any single experiment?
  - Are promising candidates waiting in the Discovery pipeline while we grind on stale experiments?
  - Is the overall experiment velocity sufficient? (Are we testing enough things?)
  - Resource allocation recommendation: where should operator time go this week?
- Generate weekly portfolio review briefing:
  - Status of each experiment (one paragraph + key metrics)
  - Recommendations with evidence
  - Suggested time allocation for the coming week
  - New candidates worth considering from Discovery pipeline

#### Outputs
- **Weekly portfolio review** (human-reviewed, recommendations approved/overridden)
- **Kill decisions** fed back to Workflow Miner as domain constraints (with learnings about why)
- **Invest decisions** trigger next iteration in Experiment Factory
- **Resource allocation recommendations**
- **Portfolio health metrics** (number of active experiments, stage distribution, signal trajectory)

#### Key Design Decisions
- **The LLM recommends. The human decides.** This is the second operator chokepoint. The Portfolio Manager is an advisor, not an executive. Its value is in forcing a structured, evidence-based review, not in making the decision.
- **Kill criteria are sacred.** They were set at inception when the operator was objective. The Portfolio Manager enforces them even when the operator is emotionally attached. The operator can override, but must explicitly acknowledge they're overriding the criteria they set.
- **Opportunity cost is visible.** Every experiment that continues consumes resources that could go to a new experiment. The Portfolio Manager makes this tradeoff explicit.
- **Learning-oriented kills.** A killed experiment isn't a failure. It's data. The kill report captures what was learned and feeds it back into the system.

#### Operator Interaction
Weekly: review the portfolio briefing, approve/override recommendations, set time allocation for the coming week. This is the primary management ritual of the BTE.

#### Technical Considerations
- Aggregation layer pulling from Signal Evaluator, Discovery pipeline, and resource tracking
- Report generation (structured markdown or equivalent)
- Historical tracking (experiment lifecycle data for pattern analysis)
- Recommendation engine (rules-based + LLM reasoning for nuanced pivot suggestions)
- Integration with operator's calendar/task system for time allocation

---

### 4.10 Module 4B: Auto-Documentarian

#### Purpose
Every experiment documents itself as a byproduct of existing. No manual content creation. The portfolio becomes a growing body of evidence that demonstrates capability, builds social proof, and teaches the system what works.

#### The Problem It Solves
Documentation is the first thing that gets dropped when an operator is busy. But documentation serves three critical purposes: social proof for future sales, pattern data for improving the system, and institutional memory for the operator. The Auto-Documentarian makes documentation automatic.

#### Inputs
- **Experiment lifecycle data** — for every experiment that advances past MVE stage:
  - Discovery evidence (what pain point, what domain)
  - MVE results (signup rates, user responses)
  - Prototype evolution (commits, iterations, pivots)
  - User feedback (from Signal Evaluator)
  - Outcome (continue, pivot, kill, and why)
- **Portfolio Manager decisions** — what was recommended, what was decided, what happened
- **Moron** (for rendering video case studies — optional)

#### Processing
- For each experiment, maintain a running case study:
  - Problem identified
  - How demand was validated
  - What was built
  - User reactions
  - Iterations and pivots
  - Outcome and learnings
- At experiment milestones (MVP launch, first user, pivot, kill, revenue), generate a case study snapshot
- If moron is available, generate a video version of the case study
- Extract patterns across experiments:
  - Which domain characteristics correlate with success?
  - Which pain intensity scores predicted actual conversion?
  - Which channels produced the best signal?
  - How accurate were Discovery Engine estimates?
  - What does the typical experiment lifecycle look like for this operator?
- Compile pattern data into system-improvement recommendations

#### Outputs
- **Case studies** per experiment (text + optional video via moron)
- **Social proof materials** fed into Domain Translator for future pitches
- **Pattern analysis** fed into Workflow Miner for improved domain selection
- **System improvement recommendations** (meta-learning about the BTE process itself)
- **Operator knowledge base** — searchable archive of everything tried, learned, and built

#### Key Design Decisions
- **Zero operator effort.** The Documentarian observes and records. The operator never writes a case study. They're generated from data already flowing through the system.
- **Honest documentation.** Failures are documented as thoroughly as successes. A portfolio that only shows wins is suspicious. A portfolio that shows disciplined experimentation — including kills — demonstrates sophistication.
- **Pattern extraction is the primary value.** Individual case studies are useful for social proof. The cross-experiment pattern analysis is what makes the whole system smarter over time.
- **Living archive.** The knowledge base grows continuously. Three months in, the operator has a searchable history of every experiment, every decision, every outcome. This is institutional memory that survives context switches and time gaps.

#### Operator Interaction
Near zero in normal operation. The operator may review case studies before they're used as social proof (quality check). The operator should review pattern analysis reports periodically to calibrate their own judgment.

#### Technical Considerations
- Event-driven data collection (hooks into other modules' outputs)
- Case study generation (LLM synthesis from structured data)
- Moron integration for video case studies (optional)
- Pattern analysis (statistical + LLM reasoning over structured experiment data)
- Searchable knowledge base (local, indexed, queryable)
- Export formats for social proof (web, PDF, video)

---

## 5. Integration Architecture

### 5.1 Data Contracts

Each module communicates through structured data. No module directly calls another. Instead, modules produce outputs in defined schemas and consume inputs from defined schemas. This enables:

- Independent development and testing of each module
- Replacement of any module without breaking the system
- Gradual rollout (modules can be added incrementally)
- Operator customization (swap out modules for domain-specific alternatives)

#### Core Data Types

```
DomainCandidate {
  id: string
  industry: string
  role: string
  workflow: string
  pain_intensity: score
  market_size: estimate
  capability_match: score
  competition_density: score
  evidence: Evidence[]
  status: "new" | "investigating" | "testing" | "active" | "killed"
  kill_reason?: string
}

PainPoint {
  id: string
  domain_candidate_id: string
  description: string
  user_language: string[]
  frequency: score
  intensity: score
  current_solutions: Solution[]
  willingness_to_pay: estimate
  persona: Persona
  channels: Channel[]
  evidence: Evidence[]
}

Experiment {
  id: string
  pain_point_id: string
  stage: "mve" | "prototype" | "product" | "killed"
  kill_criteria: KillCriteria
  signal_score: CompositeScore
  signal_trajectory: "rising" | "flat" | "declining"
  created_at: timestamp
  stage_transitions: StageTransition[]
  resources_invested: ResourceLog
}

Signal {
  id: string
  experiment_id: string
  source: "mve_analytics" | "prototype_usage" | "outreach_response" | 
          "conversation" | "partnership" | "operator_annotation"
  type: "demand" | "engagement" | "willingness_to_pay" | "organic_growth"
  value: structured_data
  timestamp: timestamp
  raw_evidence: string
}

Contact {
  id: string
  name: string
  role: string
  industry: string
  interests: string[]
  interaction_history: Interaction[]
  experiment_matches: Match[]
  relationship_state: "new" | "outreach" | "engaged" | "warm" | "cold" | "converted"
}

PitchMaterials {
  experiment_id: string
  domain: string
  value_proposition: string
  elevator_pitch: string
  email_templates: Template[]
  social_copy: PlatformCopy[]
  capability_overview: string
  roi_framing: string
  social_proof: CaseStudy[]
}
```

### 5.2 Event Bus

Modules communicate through events. When a module produces output, it emits an event that other modules can subscribe to:

```
workflow_miner.candidate_surfaced → customer_discovery_engine
discovery_engine.pain_point_identified → mve_generator, signal_evaluator
mve_generator.mve_launched → signal_evaluator
signal_evaluator.threshold_crossed → experiment_factory (if MVE validates), portfolio_manager (if kill threshold)
experiment_factory.prototype_shipped → auto_documentarian, domain_translator
domain_translator.materials_generated → exposure_scheduler, partnership_matchmaker
exposure_scheduler.response_received → signal_evaluator
partnership_matchmaker.match_found → exposure_scheduler
portfolio_manager.decision_made → workflow_miner (if kill), experiment_factory (if invest)
auto_documentarian.case_study_generated → domain_translator
auto_documentarian.pattern_detected → workflow_miner
```

### 5.3 Storage

All data is local-first. The BTE runs on the operator's machine. No cloud dependency for core operation. Data stores:

- **Experiment database** — all experiments, their states, scores, and histories
- **Contact database** — all contacts, profiles, interactions, and matches
- **Evidence archive** — raw data backing all Discovery and Signal Evaluator assessments
- **Case study archive** — generated case studies and pattern analyses
- **Configuration** — operator profile, thresholds, schedules, preferences

Optional cloud sync for backup and multi-device access, but not required for operation.

---

## 6. Sub-Projects

The BTE is too large to build as a single project. It decomposes into sub-projects that can be built and validated independently, each delivering standalone value while contributing to the whole.

### Sub-Project 1: Intelligence Layer (Workflow Miner + Customer Discovery Engine)

**Why first:** Everything downstream depends on having domain candidates and validated pain points. Without intelligence, the rest of the system has nothing to work with. This is also the most novel component — nothing like it exists for small operators.

**Standalone value:** Even without the rest of the BTE, an operator with a tool that surfaces viable domain candidates and produces structured customer discovery reports has a massive advantage over "thinking really hard about what to build."

**Epics:**
- Web scraping infrastructure (multi-source, respectful, scheduled)
- Operator capability profile system (structured input of what the operator can produce)
- Domain candidate scoring algorithm
- Customer discovery analysis pipeline (forum/community ingestion → pain point extraction → persona generation)
- Domain kill list and learning integration
- Output schema definition (feeds into all downstream modules)

**Estimated scope:** Medium-large. The scraping infrastructure and LLM analysis pipelines are the heavy lifts.

**Validation:** Run it against the operator's own situation. Does it surface domains the operator recognizes as viable? Does the discovery output match what the operator already knows about domains they're in?

---

### Sub-Project 2: Signal Infrastructure (Signal Evaluator + Portfolio Manager)

**Why second:** Once experiments start running (even manually, without the MVE Generator or Experiment Factory), the operator needs structured evaluation and portfolio management. These two modules are the "brain" of the system.

**Standalone value:** Any operator running multiple experiments benefits from structured signal evaluation and disciplined portfolio review, even if every other step is manual.

**Epics:**
- Signal ingestion adapters (analytics APIs, manual input, email parsing)
- Composite scoring engine (configurable weights, normalization across signal types)
- Trajectory tracking (time-series signal data)
- Threshold system (configurable, per-experiment kill/advance criteria)
- Portfolio review report generation
- Recommendation engine (continue/pivot/kill logic)
- Weekly review ritual tooling (briefing generation, decision recording)

**Estimated scope:** Medium. The scoring and recommendation logic is the core challenge.

**Validation:** Apply to existing experiments (solar simulator, moron). Does the Signal Evaluator produce assessments the operator agrees with? Does the Portfolio Manager make recommendations the operator finds useful?

---

### Sub-Project 3: MVE Pipeline (MVE Generator + Moron Integration)

**Why third:** With intelligence surfacing candidates and signal infrastructure ready to evaluate, the operator needs a way to test demand cheaply. The MVE Generator is the experiment launch pad.

**Standalone value:** Rapid, cheap demand testing for any concept. Useful even outside the full BTE context.

**Epics:**
- Value proposition generator (pain point → one-liner)
- Landing page generator (templated static sites with analytics)
- Moron integration for explainer video generation
- Deployment automation (one-command push to hosting)
- Analytics integration (page views, signups, video engagement)
- Channel-specific copy generation (social, email, ad copy)

**Estimated scope:** Medium. Landing page generation and deployment are well-understood problems. Moron integration depends on moron's maturity.

**Validation:** Generate MVEs for domain candidates surfaced by the Intelligence Layer. Do they look professional enough to put in front of real people? Does the analytics integration produce data the Signal Evaluator can ingest?

---

### Sub-Project 4: Connection Layer (Domain Translator + Partnership Matchmaker + Exposure Scheduler)

**Why fourth:** Once experiments are generating signal, the operator needs to connect with people efficiently. This layer transforms outreach from ad-hoc to systematic.

**Standalone value:** Any operator doing outreach benefits from translated pitch materials, contact-experiment matching, and scheduled outreach management.

**Epics:**
- Domain Translator: capability-to-outcome mapping engine, industry-specific pitch generation, ROI framing generator
- Partnership Matchmaker: contact database, profile enrichment, experiment-contact matching algorithm, network gap analysis
- Exposure Scheduler: outreach sequence generator, scheduling system, response tracking, follow-up automation, weekly summary generation
- Integration between all three (materials → targets → outreach → tracking)

**Estimated scope:** Large. Three interconnected modules. The Matchmaker's contact profiling and the Scheduler's tracking system are the heaviest components.

**Validation:** Use on real outreach for active experiments. Does the Domain Translator produce materials the operator would actually send? Does the Matchmaker surface useful connections? Does the Scheduler reduce the activation energy of outreach?

---

### Sub-Project 5: Metabolism Layer (Auto-Documentarian + System Learning)

**Why last:** Requires a running system with experiments generating data to document and analyze. Premature without the other layers producing material.

**Standalone value:** Automated case study generation and pattern extraction. Useful once there's any experiment history to analyze.

**Epics:**
- Experiment lifecycle event capture (hooks into all other modules)
- Case study generation pipeline (structured data → narrative → optional moron video)
- Pattern extraction engine (cross-experiment statistical analysis + LLM reasoning)
- Knowledge base (searchable archive of all experiments, decisions, outcomes)
- Social proof packaging (formatted case studies for use by Domain Translator)
- System improvement recommendations (meta-analysis of BTE process effectiveness)

**Estimated scope:** Medium. Event capture is straightforward. Pattern extraction is the intellectually challenging part.

**Validation:** Generate case studies for existing experiments. Are they accurate? Would the operator use them as social proof? Does the pattern analysis surface insights the operator finds non-obvious?

---

## 7. Sequencing and Fog of War

The sub-projects are ordered by dependency and standalone value. However, the fog of war constraint applies here too. Each sub-project will reveal information that changes the plan for subsequent sub-projects. The sequencing should be treated as a starting direction, not a fixed roadmap.

### Principles

- **Build the next sub-project only after the previous one is validated.** Don't stack assumptions.
- **Each sub-project should be usable standalone.** If the BTE project is killed at any point, whatever's been built still has value.
- **Manual processes fill gaps.** Before Sub-Project 3 exists, the operator creates MVEs manually. Before Sub-Project 4 exists, the operator does outreach manually. The system replaces manual processes incrementally.
- **The BTE eats its own cooking.** The BTE is experiment #3. It should be evaluated by the same Signal Evaluator it contains. If the BTE isn't generating signal (interest from other operators), it should be subject to the same kill criteria as any other experiment.

### Realistic Expectations

- Sub-Projects 1-2 are the foundation. Without Intelligence and Signal, the BTE doesn't function.
- Sub-Project 3 is where the system starts producing externally visible output (MVEs that real people see).
- Sub-Project 4 is where the system starts generating real business connections.
- Sub-Project 5 is optimization. The system works without it; it works better with it.
- The full system is probably 3-6 months of work depending on parallel execution and pipeline capacity.
- The system should be generating value (surfacing real domain candidates, producing real MVEs) within the first sub-project.

---

## 8. Success Criteria

### For the BTE as a Product (Experiment #3)

- At least 3 other operators express interest in using the system after seeing a demo
- At least 1 operator other than the builder successfully runs the Intelligence Layer against their own domain
- Signal Evaluator shows positive trajectory on demand signals (signup rates, demo requests, willingness to pay conversations)
- The system surfaces at least one domain candidate that the operator would not have found manually

### For the BTE as Internal Tool

- Experiment velocity increases: the operator is running more concurrent experiments than before the BTE existed
- Kill decisions happen faster: experiments that aren't working get killed in weeks, not months
- Outreach volume increases without proportional increase in operator time
- The Portfolio Manager review becomes a weekly ritual that the operator finds genuinely useful
- At least one experiment sourced through the Intelligence Layer reaches the prototype stage

### Kill Criteria for the BTE Itself

- After 3 months: if the Intelligence Layer hasn't surfaced any domain candidates the operator finds compelling, reassess the approach
- After 6 months: if no external operator has shown interest in using the system, reconsider whether this is a product or just internal tooling
- If the operator finds themselves manually overriding the system's recommendations more than 50% of the time, the system's judgment isn't calibrated and needs fundamental rework

---

## 9. Competitive Landscape

### What Exists

| Category | Examples | Why They Don't Solve This |
|---|---|---|
| CRM | HubSpot, Salesforce | Manages existing pipeline. Doesn't generate pipeline from zero. |
| Marketing automation | Mailchimp, ActiveCampaign | Sends messages. Doesn't know what to say or who to say it to. |
| Market research | SEMrush, SimilarWeb | Website/SEO focused. Doesn't identify workflow pain points. |
| Idea validation | Lean Canvas, Strategyzer | Frameworks, not tools. Operator still does all the work manually. |
| AI marketing | Jasper, Copy.ai | Generates copy. Doesn't know what to market or to whom. |
| Freelance platforms | Upwork, Fiverr | Aggregates demand but commoditizes supply. Race to the bottom. |
| Business consulting | McKinsey → solo consultants | Expensive, produces reports not systems, doesn't execute. |
| Startup tools | Y Combinator, Indie Hackers | Community and advice. Not systematic tooling. |

### BTE's Unique Position

No existing tool addresses the full loop: discover → validate → build → connect → evaluate → decide. Each existing tool covers one small piece. The BTE's value is in the integration and the closed feedback loop. Signal from outreach feeds back into discovery. Patterns from killed experiments improve future domain selection. The system learns.

The closest analog isn't a software tool. It's a startup studio (Idealab, Pioneer Square Labs) — but those are organizations with teams, not tools an individual operator can run.

---

## 10. Risk Register

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Intelligence Layer surfaces garbage candidates | Medium | High | Validate against known domains first. Operator reviews before deep-dive. Tune scoring weights. |
| Discovery Engine analysis is shallow or wrong | Medium | Medium | Cross-reference multiple sources. Flag confidence levels. Operator injects domain knowledge. |
| MVEs don't generate enough traffic to produce signal | High | Medium | Include channel-specific distribution strategy. Budget for small ad spend on promising MVEs. |
| Operator ignores Portfolio Manager recommendations | Medium | High | Design the review ritual to be low-friction. Make override decisions explicit and documented. |
| System becomes another Hobart (infrastructure the operator loves building instead of using) | High | Critical | BTE eats its own cooking. Subject to its own kill criteria. External validation required by month 6. |
| Privacy/scraping legal issues | Medium | Medium | Respect robots.txt. Use only public data. No account impersonation. Legal review of scraping scope. |
| LLM costs at scale (many experiments, continuous scraping) | Low | Medium | Optimize context usage. Cache aggressively. Batch processing where possible. |
| Operator time overwhelmed by too many concurrent experiments | Medium | High | Portfolio Manager enforces limits. Recommended max concurrent experiments: 3-5 active, rest in discovery or hibernation. |

---

## 11. Open Questions

These should be resolved during Sub-Project 1 implementation, not before:

1. **What data sources produce the highest-quality domain candidates?** Job postings vs. forums vs. SaaS pricing pages vs. freelancer listings — which is the best signal?
2. **What's the right granularity for the operator capability profile?** Too coarse and everything matches. Too fine and nothing matches.
3. **How do we handle domains the operator has no existing knowledge of?** The Discovery Engine can research, but the operator needs enough context to evaluate the output.
4. **What's the minimum viable version of Signal Evaluator that's useful?** A spreadsheet with manual input? A structured form? Full analytics integration?
5. **How should the weekly Portfolio Manager review be structured?** Time-boxed? Async? What's the right ritual to ensure it happens?
6. **What does the BTE look like for non-software operators?** A photographer, a CNC shop, a consultant — do the modules still make sense? What needs to change?
7. **Is the event bus architecture necessary from the start, or can modules communicate through file-based data exchange initially?** Simplicity vs. scalability tradeoff.
8. **How does the design thinking class curriculum map to BTE modules?** Can class exercises directly feed the Intelligence Layer?

---

## 12. The Meta-Play

The BTE is experiment #3 in its own portfolio. It will be evaluated by its own Signal Evaluator, managed by its own Portfolio Manager, and documented by its own Auto-Documentarian. If it works, it proves itself. If it doesn't, it fails its own test.

But even in the failure case, Sub-Projects 1-3 (Intelligence Layer, Signal Infrastructure, MVE Pipeline) have standalone value as internal tools that make experiments #1, #2, and #4-#20 more effective. The BTE doesn't have to succeed as a product to justify its construction. It just has to make the experimentation loop faster and smarter.

The best outcome: the BTE becomes both the engine that finds product-market fit for the operator AND a product that other stalled operators pay for. The operator uses the BTE to sell the BTE.

The acceptable outcome: the BTE remains internal tooling that significantly increases the operator's experiment velocity and kill discipline, leading to product-market fit through a different experiment in the portfolio.

The kill outcome: after 6 months, the BTE hasn't improved experiment velocity or attracted external interest. Learnings are captured, patterns are extracted, and the operator moves on — using whatever modules proved useful as standalone tools.

In all three outcomes, the operator is better off than before. That's the hallmark of a well-structured experiment.
