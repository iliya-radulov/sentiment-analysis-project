# SignalGame — Short User Manual

Welcome to **SignalGame**! Instead of trusting dramatic headlines at face value, SignalGame reads the **full text** of articles or posts, strips out clickbait spin, and uses **game theory** to predict what key players are likely to do next.

---

## 1. The Big Picture (3 Simple Steps)

1. **Bring in an article or post** (*De-Spin Reader* tab) — paste text (like a LinkedIn post), drop a web URL, or fetch RSS feeds.
2. **Read the De-Spun truth** — check what the body *actually* says, how exaggerated the headline was, and whether it reports real actions or just talk.
3. **Simulate the outcome** (*Strategic Arena* tab) — either **Spawn Scenario** to turn an article into a brand-new strategic game, or **Apply** it to an existing scenario to see how the new evidence shifts the forecast.

---

## 2. De-Spin Reader — Options & Labels

### Adding Content (Left Sidebar)
* **Paste:** Best for LinkedIn posts, paywalled snippets, or messages. Enter the headline/hook and paste the full body text.
* **URL:** Paste a link to any blog, Substack, or open news article. The app automatically downloads and extracts the full article body.
* **RSS:** Subscribe to independent blogs or news feeds and click **Fetch & De-Spin All** to pull the latest stories automatically.
  * *Context (Long-form Blog):* Deep analysis, newsletters, essays.
  * *Pulse (Social / Fast):* Breaking feeds, Hacker News, fast updates.
  * *Anchor (Primary Docs):* Official releases, filings, primary data.

### Reading an Article Card
* **De-Spun Core Message:** A plain-English summary of what the full body text actually says—shown *before* the original headline so you aren't anchored by clickbait.
* **Language Badge (`EN`, `BG`, `DE`, etc.):** Automatically detects the original language and translates the analysis into English so articles from different countries can feed into the same scenario.
* **Headline Spin (`0/100` to `100/100`):** Measures how much the headline exaggerates, omits caveats, or contradicts the body text.
  * `0–34` *(Green)*: Accurate, grounded headline.
  * `35–64` *(Amber)*: Moderate framing spin or missing context.
  * `65–100` *(Red, struck-through)*: Heavy clickbait or misleading title.
* **Signal Type Badges:**
  * **Costly Action** *(Green)*: Concrete actions that cost money, legal commitment, or effort (laws signed, formal filings, products shipped, empirical studies). *Moves forecasts strongly.*
  * **Mixed Signal** *(Amber)*: Real facts mixed with commentary or speculation. *Moves forecasts moderately.*
  * **Cheap Talk** *(Red)*: Rumors, hot takes, bluffs, or opinions without hard backing. *Automatically discounted so hype doesn't trick the forecast.*

### Story Clusters & Anti-Echo-Chamber Mode
Toggle **Story Clusters** at the top of the Reader to automatically group multiple articles covering the *same* underlying event (even across different languages!):
* **Spin Spread (`min → max / 100`):** Shows side-by-side how grounded outlets vs. clickbait posts spun the exact same story.
* **Source Roles & Echo Filtering:**
  * **Primary Breaker (`1×`):** The strongest primary-evidence source anchoring the story.
  * **Independent (`+Boost`):** Brings new verifiable facts or documents, adding a diminishing-returns corroboration boost (e.g., `1.19×`, `1.31×`).
  * **Derivative Echo (`0×`):** Near-duplicates or high-spin hot takes that add zero new evidence—discounted to **`0×` extra weight** so 5 blogs repeating 1 rumor never count 5 times in the Arena!
* **Grouping Sensitivity (`Broad` / `Balanced` / `Strict`):** Adjust how tightly stories must match to merge into one cluster.
* **AI Cross-Compare:** Uses your local Ollama / API to write a crisp comparison of what each source emphasized, exaggerated, or left out.

### Card Action Buttons
* **Re-analyze:** Re-runs the NLP extraction using your currently selected AI model.
* **Spawn Scenario:** Creates a **brand-new Game-Theory Arena** directly from that article (auto-generating the forecast question, the `0–100` scale, and 3–6 real stakeholders).
* **Apply →:** Feeds this article's evidence into an **existing** scenario to update stakeholder positions and re-calculate the forecast.
* **Inspect Hard Facts, Cheap Talk & Extracted Actors:** Expands the card to compare verified facts side-by-side against hype and view the raw full text.

---

## 3. Strategic Arena — Game-Theory Controls

### Scenario Bar & Top Metrics
* **Scenario Selector & `+ New Scenario`:** Switch between active topics or create your own custom question from scratch.
* **Equilibrium (`0–100`):** Where the tug-of-war settles after all stakeholders bargain and form coalitions.
* **Threshold (Yellow dashed line):** The tipping point on the `0–100` scale where the answer to your forecast question flips toward "Yes."
* **Stability (`0–100%`):** High stability means players have converged around a consensus; low stability means high polarization between opposing camps.

### Spatial Bargaining Simulation
* **0–100 Spectrum:** Every bubble is a stakeholder positioned between the two opposite outcomes labeled at the left (`0`) and right (`100`) ends.
* **Play Rounds / Round Slider (`R0` → `R6`):** Replays 6 rounds of coalition bargaining. Watch weaker or low-salience players get pulled toward stronger coalitions until an equilibrium forms.

### The 4 Stakeholder Sliders ("What-If" Testing)
Drag any slider in the **Stakeholder State Table** to test *"What if this player changed their mind or lost power?"*:
* **Position (`0–100`):** Which outcome the stakeholder currently pushes for.
* **Leverage (`5–100%`):** Their real-world power, budget, legal authority, or market share *(controls bubble size)*.
* **Salience (`5–100%`):** How intensely they care about this issue right now vs. being distracted elsewhere *(controls bubble glow; high leverage + high salience = stubborn resistance to pressure)*.
* **Credibility (`5–100%`):** Whether their past threats and promises hold up. Low credibility flags potential bluffing and reduces their pull on others.

*(Use **`+ Add Stakeholder`** to introduce a new player anytime, or the trash icon to remove one.)*

### Top-Rival 2×2 Strategic Matrix (Nash Equilibrium)
Pits the two strongest opposing players head-to-head with two choices—**Compromise** or **Hardline**:
* **`(p1, p2)` Payoffs:** Higher numbers are better for Player 1 (first number) and Player 2 (second number).
* **`PURE NASH` (Green cell):** A stable outcome where neither rival can improve their score by unilaterally changing tactics.
* **Mixed Equilibrium:** Shown when there is no single calm compromise (like a game of *Chicken*), estimating the probability each side plays Hardline.
* **Cheap-Talk Alert:** Warns you when a loud player has high salience but low credibility (likely bluffing).

---

## 4. Forecasting Council & Top-Right Engine Pill

* **Probability Gauge (`%`):** Combines the deterministic game-theory equilibrium (`75%` weight) with the historical **Base Rate** (`25%` weight), plus bounded AI refinement.
* **Stakeholder Strategist vs. Base-Rate Skeptic:** Two opposing analytical voices—one explaining why power dynamics point one way, the other warning what could go wrong or where hype might mislead you.
* **What Would Change This Forecast:** Concrete real-world events to watch for next.
* **Evidence Audit Log:** Keeps a transparent trail of every article applied and how many points it shifted each stakeholder.
* **Top-Right Engine Pill (`Ollama` / `API`):** Click anytime to choose which local **Ollama** model runs on your Mac, or optionally switch to a Cloud API.

---

## 5. Outcome Resolution & Brier Scoreboard

* **Resolving a Scenario:** In the **Strategic Arena**, click **Resolve Outcome** (`Happened (YES)` or `Did Not Happen (NO)`) once the real-world answer is known—or anytime you want to test scoring (click **Reopen Scenario** to undo in 1 click).
* **Reading Your Brier Score (`0.000 → 1.000`, Lower = Better):**
  * `0.000`: Perfect crystal ball.
  * `0.001 – 0.090`: **Sharp Hit**.
  * `0.091 – 0.250`: **Calibrated** (beats a 50/50 coin flip).
  * `> 0.250`: **Miss** (worse than guessing 50/50).
* **Game-Theory Edge & Source Feedback:** The **Scoreboard** compares your Brier score against the passive **Base Rate** and automatically credits sources in **Source Track Record** whose evidence pushed the forecast toward the real outcome.

