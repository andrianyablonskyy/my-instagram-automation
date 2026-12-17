# Personal brand automation: Andrian Yablonskyy (@andrian.yablonskyy)

Goal: turn a personal brand into a steady pipeline of **consulting leads** for my firm's
connected-product services (hardware, embedded, connectivity, security, OTA, data safety and
backups, reliability, monetization), starting with Instagram and expanding to LinkedIn,
YouTube Shorts, X and Threads.

This repository holds two things:

1. **The strategy** (this file, plus [`docs/research.md`](docs/research.md) and
   [`docs/profile.md`](docs/profile.md)).
2. **The automation**: a GitHub Action that logs in to Instagram through the official
   Instagram Graph API, analyses hashtag and competitor trends, and publishes a post every time
   a branch or tag named `post-YYYYMMDD-HHMMSS` is created. Setup is in
   [`docs/setup.md`](docs/setup.md).

---

## 1. Positioning

**One sentence:** *I help healthcare, automotive and industrial companies turn a product idea
into a connected device ecosystem that is secure, updatable, reliable and profitable, and I
translate between the business people who want it and the engineers who build it.*

Why this works: most visible "architect" creators sit at one of two extremes.

| Who is loud today | What they talk about | Gap I fill |
|---|---|---|
| System-design educators (ByteByteGo style) | Cloud/backend diagrams for interview prep | Nothing about hardware, regulation, field failures |
| Embedded experts (Beningo, Koopman style) | Deep firmware, safety, process | Little about business case, monetization, stakeholder alignment |
| Automotive / medtech cyber voices | Compliance (UN R155, ISO 21434, FDA 524B, IEC 62304) | Rarely show the whole product ecosystem end to end |
| Consultancies' company pages | Polished but faceless | No personal trust, low engagement |

**My lane: "the ecosystem architect".** I own the space *between* the client's need and the
shipped, monetized fleet of devices. Every post should answer one of: *what will this cost,
what can go wrong in the field, how do we keep it secure and updatable, how does it make money.*

## 2. Ideal clients (who the content is for)

| Persona | Pain they feel | Hook that stops them |
|---|---|---|
| **CTO / VP Engineering at a scale-up** (medtech, mobility, industrial IoT) | Prototype works, production fleet doesn't; OTA, security, cloud cost | "Your prototype is 20% of the work. Here's the other 80%." |
| **Founder / CEO with a hardware idea** | Doesn't know what to build vs. buy, fears budget overrun | "Before you hire 10 firmware engineers, answer these 5 questions." |
| **Product manager in a regulated domain** | Regulation (EU CRA, FDA cybersecurity, UN R155/R156) lands on their roadmap | "The EU Cyber Resilience Act will block your product launch if…" |
| **Head of service / operations** | Devices in the field fail, no telemetry, no backup | "We bricked 0 devices across N OTA updates. The 4 rules." |
| **Secondary: engineers & architects** | Career growth, want to think like an architect | Amplifiers: they share, comment and refer their bosses |

Engineers are not the buyers but they are the **distribution**: they share posts to the
decision makers. Write so an engineer nods and a CTO understands.

## 3. What the research says (summary)

Full notes and the benchmark list are in [`docs/research.md`](docs/research.md).

- **Audience interests that perform** in this niche: real failure stories ("we bricked
  devices"), cost breakdowns, regulation explained simply (EU CRA, UN R155/R156, FDA 524B,
  IEC 62304), architecture diagrams, SDV / software-defined everything, edge AI, and
  "build vs. buy" decisions.
- **Formats:** on Instagram, *carousels* earn saves and reach non-followers; *Reels* earn
  shares and watch time. Shares (sends) and saves rank above likes and comments. The first
  1-3 seconds decide whether a Reel spreads.
- **Hooks that work** for technical-business audiences:
  - Contrarian: "Stop adding OTA at the end of the project."
  - Number + outcome: "3 architecture decisions that cut our cloud bill by 40%."
  - Fear of regulation: "From 2027 this firmware will be illegal to sell in the EU."
  - Story: "A pacemaker vendor called me at 2am. Here's what broke."
  - Checklist promise: "Save this before your next device design review."
- **Hashtags** now matter less than the content itself (Instagram limits a post to a handful
  of hashtags). Use 3-5 precise ones; the automation picks them from live trend data.
- **LinkedIn** is where B2B buyers in automotive and medtech actually spend time; Instagram
  builds the face and personality and feeds LinkedIn and the website. Plan for cross-posting
  from day one.

## 4. Content pillars

| # | Pillar | Share | Example post |
|---|---|---|---|
| 1 | **Ecosystem blueprints** | 30% | Carousel: "Anatomy of a connected medical device: 9 layers from sensor to billing" |
| 2 | **Field stories & failures** | 20% | Reel: "The OTA update that almost recalled 10,000 cars" (anonymized) |
| 3 | **Regulation made simple** | 15% | Carousel: "EU Cyber Resilience Act in 8 slides for product owners" |
| 4 | **Business of devices** | 15% | Carousel: "5 ways to monetize a device after you sold it" (subscriptions, data, service) |
| 5 | **Architect's mindset** | 10% | Reel: "How I turn a stakeholder wishlist into requirements in 1 workshop" |
| 6 | **Behind the scenes / personal** | 10% | Photo: workshop with a client team, lab bench, conference talk |

Every post ends with **one** call to action, rotating between: *save*, *send to your CTO*,
*comment a keyword to get the checklist*, *book a 20-min architecture review (link in bio)*.

## 5. Formats and cadence

| Format | Per week | Why |
|---|---|---|
| Carousel (6-10 slides, 1080x1350) | 2 | Saves, non-follower reach, easy to repurpose to LinkedIn PDF posts |
| Reel (15-45 s, face + whiteboard / diagram) | 2 | Shares, discovery, personality |
| Single image / quote / photo | 1 | Consistency, personal touch |
| Stories | Daily, manual | Polls, Q&A, behind the scenes, drive DMs |

Posting windows to start with: Tue-Thu 07:30-09:00 and 12:00-13:00 CET (European engineers
and managers), adjust after 4 weeks from Instagram insights.

## 6. Funnel and monetization

```
Reel / carousel (reach)  ->  profile + bio (positioning)  ->  link in bio
     -> lead magnet: "Connected Device Readiness Checklist" (PDF, email capture)
     -> DM keyword automation ("comment OTA")  ->  20-min architecture review call
     -> paid offers:
          1. Architecture review / audit (fixed price, 1-2 weeks)
          2. Ecosystem blueprint workshop (stakeholders + requirements + roadmap)
          3. Fractional chief architect retainer
          4. Team training (OTA, security, CRA readiness)
```

Proof assets to build in parallel: 3 anonymized case studies, 1 public talk per quarter,
testimonials, a simple landing page per offer.

## 7. KPIs

| Stage | Metric | 90-day target |
|---|---|---|
| Reach | Accounts reached, % non-followers | 50k / >60% |
| Resonance | Saves + shares per post | >2% of reach |
| Audience | Followers (quality > quantity) | +1,000 relevant |
| Conversion | Profile visits -> link clicks | >5% |
| Pipeline | Discovery calls booked | 6+ |
| Revenue | Signed engagements | 1-2 |

The automation writes a trend report each run (`reports/`), which is the input for the
monthly review.

## 8. 90-day roadmap

| Weeks | Focus |
|---|---|
| 1-2 | Switch account to Professional (Creator or Business), update bio and highlights ([`docs/profile.md`](docs/profile.md)), set up this repo's secrets, publish 6 "foundation" posts (who I am, what I solve, 4 blueprints). |
| 3-6 | Run the 5-posts-per-week cadence. Test hooks: same topic, 2 hooks, compare. Launch the lead-magnet checklist. |
| 7-10 | Double down on the 2 best pillars. Start LinkedIn cross-posting (same carousels as PDF). Collaborate with 2 creators from the benchmark list (collab posts, live). |
| 11-13 | Add YouTube Shorts and Threads to the automation. Publish first case study. Review KPIs, adjust offers and pricing. |

## 9. Multi-platform plan

| Platform | Role | Automation status |
|---|---|---|
| Instagram | Face, personality, reach | **Implemented** (this repo) |
| LinkedIn | B2B buyers, case studies, long text | Next: same post folder, `linkedin:` section in `post.yml` |
| YouTube Shorts | Reach, search | Later: reuse Reels |
| Threads / X | Quick takes, regulation news | Later |

The post format (`posts/<id>/post.yml`) is already platform-neutral so new publishers can be
added without changing the content workflow.

---

## How the automation works

```
git tag post-20261218-080000  (or create a branch with that name)
        |
        v
.github/workflows/publish.yml
  1. Validate the ref name and find posts/post-20261218-080000/
  2. "Login": verify the Instagram access token and account (Graph API)
  3. Trend analysis: hashtag top media + benchmark accounts -> reports/
  4. Build the caption (+ best-performing hashtags if auto_hashtags: true)
  5. Publish image / carousel / reel; skip if already published
  6. Job summary + report artifact
```

Other workflows:

- `trends.yml`: weekly trend report, committed to `reports/`.
- `token-refresh.yml`: refreshes the long-lived Instagram token before it expires.

Quick start for a new post:

```bash
python scripts/new_post.py --type carousel          # creates posts/post-<now>/
# edit posts/post-<now>/post.yml, then render text slides to JPEG:
python scripts/render_slides.py posts/post-<now>
git add posts && git commit -m "Add post" && git push
git tag post-<now> && git push origin post-<now>     # publishes
```

Set `dry_run: true` in `post.yml`, or leave the secrets empty, to run everything without
publishing.

See [`docs/setup.md`](docs/setup.md) for the one-time Meta app and secrets setup.

> **Note:** this repository is public. Secrets are safe in GitHub Secrets, but the strategy
> and upcoming post drafts are visible to anyone. Images must be publicly reachable for the
> Instagram API, which is why the workflow uses raw GitHub URLs. If you make the repo private,
> set `MEDIA_BASE_URL` to a public bucket/CDN instead.
