# Personal brand automation: Andrian Yablonskyy (@andrian.yablonskyy)

Goal: **grow an audience, advertise my firm's services inside every post, and sell
consulting** for connected products (hardware, embedded, connectivity, security, OTA, data
safety and backups, reliability, monetization). Content is automated: animated "hack" videos
in my own voice with subtitles, and short funny captions (max 500 characters). Instagram
first, then LinkedIn, YouTube Shorts, X and Threads.

This repository holds two things:

1. **The strategy** (this file, plus [`docs/research.md`](docs/research.md) and
   [`docs/profile.md`](docs/profile.md)).
2. **The automation**: a GitHub Action that logs in to Instagram through the official
   Instagram Graph API, renders animated Reels (voiceover, subtitles, built-in ad scene),
   analyses hashtag and competitor trends, and publishes a post every time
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

## 4. The three engines: growth, built-in advertising, sales

Every post does all three jobs at once. No "pure ad" posts: the advert is built into
useful, funny content.

```
 GROWTH                         BUILT-IN ADVERTISING                 SALES
 animated "hack" Reels    ->    every video ends with a 3-5 s   ->   lead magnet / free review
 with my voice + subtitles      "WORK WITH ME" scene, every          -> discovery call
 shares, saves, follows         caption has one offer CTA            -> paid offer
```

### 4.1 Growth engine (reach and followers)

| Lever | How |
|---|---|
| **Format** | Animated 20-40 s Reels: kinetic text, my own voice, burned-in subtitles (most people watch muted), one hack or trick per video |
| **Hook in 1.5 s** | First scene = the pain as a joke: "Your OTA update bricked 10,000 devices? Happy Monday." |
| **Series** | Numbered series people binge and follow for: `HACK #n` (embedded/IoT tricks), `ROAST MY ARCHITECTURE`, `REGULATION IN 30 S`, `COST OF A DEVICE` |
| **Share triggers** | "Send this to the colleague who says *we'll add OTA later*". Sends are the strongest reach signal. |
| **Save triggers** | Checklists, numbers, before/after; "save it before your next release Friday" |
| **Collabs** | Collab Reels with embedded / medtech / automotive creators from [`docs/research.md`](docs/research.md) |
| **Carousels** | 1 per week for saves and non-follower reach; same content becomes a LinkedIn PDF post |

### 4.2 Built-in advertising (every post sells, softly)

- Offers live in [`config/brand.yml`](config/brand.yml) under `offers:`. Each has a caption
  CTA line and a video "ad scene" (short line on screen plus a voice line).
- The automation adds the offer to **every** post: the CTA line goes into the caption (if it
  fits 500 characters), and Reels get a final `WORK WITH ME` scene. Offers rotate
  automatically, or a post can pick one with `ad: <offer id>` (or `ad: none`).
- Mix: about 70% of posts advertise the free entry offers (free review, checklist), 30% the
  paid ones (audit, workshop). The ad is never longer than 15% of the video.

### 4.3 Sales engine (from follower to client)

```
Reel / carousel  ->  CTA: "Comment CHECKLIST" / "DM AUDIT" / "Link in bio"
   -> DM keyword auto-reply (Instagram's built-in automated replies or a ManyChat-type tool)
   -> lead magnet: Connected Device Readiness Checklist (email captured)
   -> free 20-min architecture review ("I roast your device architecture")
   -> paid offers:
        1. OTA & security audit: fixed price, 2 weeks
        2. Ecosystem blueprint workshop: stakeholders, requirements, roadmap
        3. Fractional chief architect retainer
        4. Team training: OTA, security, EU CRA readiness
```

Proof that sells: 3 anonymized case studies (video + carousel), client quotes as Stories
highlights, and a monthly "what I fixed this month" Reel.

## 5. Content style: animated hacks, my voice, funny captions

| Rule | Detail |
|---|---|
| **Video** | Generated automatically from a short scene script in `post.yml`: animated headline per scene, progress bar, karaoke subtitles, ad scene at the end |
| **Voice** | My own voice: an ElevenLabs clone of it (fully automatic), or my own recordings per scene. Native language versions possible with the multilingual model |
| **Subtitles** | Always burned in (3 words at a time, current word highlighted) and saved as `.srt` |
| **Tone** | Light and funny: a senior engineer joking at the coffee machine. Self-irony about tech pain, no corporate speak |
| **Caption** | **500 characters max** including CTA and hashtags (enforced by the automation). Structure: joke hook, the hack in 2-3 sentences, save/share nudge, offer CTA, 3-5 hashtags |
| **One idea** | One hack per post. If it needs two, it's two posts |

**Content themes (what the hacks are about)**

| # | Theme | Share | Example hook |
|---|---|---|---|
| 1 | OTA, firmware and reliability hacks | 30% | "Your OTA bricked 10k devices? Happy Monday." |
| 2 | Security and regulation in 30 s (EU CRA, UN R155, FDA) | 20% | "Your device is illegal in the EU from 2027. Here's the 30-second fix list." |
| 3 | Business of devices: cost, monetization, build vs. buy | 20% | "Your device makes money once. Here's how to make it pay monthly." |
| 4 | Architect's life: stakeholders, requirements, workshops | 15% | "The CEO wants AI, the CFO wants cheap, the engineer wants Rust." |
| 5 | Field stories and roasts | 15% | "Roast my architecture #3: a smart pill box with 4 clouds" |

## 6. Cadence

| Format | Per week | Notes |
|---|---|---|
| Animated hack Reel | 3 | Fully automated: script in `post.yml` -> tag -> rendered and published |
| Carousel | 1 | Saves, LinkedIn repurpose |
| Story set | Daily, manual | Polls, Q&A, DM keyword prompts |
| Collab or live | 1-2 per month | Growth spikes |

Posting windows to start with: Tue-Thu 08:00-09:30 and 12:30-13:30 Kyiv time (Europe/Kyiv); adjust after 4
weeks of insights.

## 7. KPIs

| Stage | Metric | 90-day target |
|---|---|---|
| Reach | Accounts reached, % non-followers | 50k / >60% |
| Resonance | Saves + shares per post | >2% of reach |
| Audience | Followers (quality > quantity) | +1,000 relevant |
| Conversion | Profile visits -> link clicks | >5% |
| Advertising | CTA actions (keyword comments + DMs + link clicks) per post | >10 |
| Pipeline | Discovery calls booked | 6+ |
| Revenue | Signed engagements | 1-2 |

The automation writes a trend report each run (`reports/`), which is the input for the
monthly review.

## 8. 90-day roadmap

| Weeks | Focus |
|---|---|
| 1-2 | Switch account to Professional (Creator or Business), update bio and highlights ([`docs/profile.md`](docs/profile.md)), set up this repo's secrets, clone my voice in ElevenLabs, publish the intro carousel and the first 3 `HACK #n` Reels. |
| 3-6 | Run 3 Reels + 1 carousel per week. Test hooks: same hack, 2 hooks, compare. Launch the checklist lead magnet and DM keyword replies. |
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
  3. Render the animated Reel if post.yml has video scenes:
     voiceover (my cloned voice) + subtitles + ad scene -> reel.mp4 + reel.srt
  4. Trend analysis: hashtag top media + benchmark accounts -> reports/
  5. Build the caption (<= 500 chars: text + offer CTA + best hashtags)
  6. Publish image / carousel / reel; skip if already published
  6. Job summary + report artifact
```

Other workflows:

- `schedule.yml`: every 15 minutes, publishes posts marked `auto_publish: true` once the time
  in their folder name has passed (it creates the tag for you). See
  [`docs/content-calendar.md`](docs/content-calendar.md).
- `trends.yml`: weekly trend report, committed to `reports/`.
- `token-refresh.yml`: refreshes the long-lived Instagram token before it expires.

Quick start for a new post:

```bash
python scripts/new_post.py --type reel              # animated hack video (or carousel/image)
# edit posts/post-<now>/post.yml (scenes + caption). Optional local preview:
PYTHONPATH=src python -m igauto render post-<now>     # needs ffmpeg
# carousels: python scripts/render_slides.py posts/post-<now>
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
