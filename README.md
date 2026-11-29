# CacheFit

CacheFit helps support teams decide whether their cache is good enough to cut API spending or whether they should keep paying for live answers. It uses Flagsmith to compare both routes and shows how many calls the cache saves and which questions it gets wrong.

The demo uses SaaS billing, where pausing, cancelling and upgrading require different answers even when the questions look similar. Other teams could run the same test on store returns and order changes, account access at an IT helpdesk, or common product documentation questions.

**Less is more.** In this A/B test, a conversion is an API call, so fewer conversions means fewer requests to pay for. The experiment also measures how many correct answers those calls buy after accounting for mistakes.

## Hypothesis

Over 200 simulated support searches, using Flagsmith to enable cache-first routing will increase net correct answers per API call by at least 20% compared with calling the API for every search.

## Why these choices?

- **Why Flagsmith?** It assigns each simulated user to a route and supplies the cache treatment's similarity cutoff. The app uses the flag value to decide what to do. A support team can set the rollout size from Flagsmith and use the same flag to choose a default after the experiment. The app handles matching questions and returning answers.
- **Why compare direct calls and cache-first?** Direct calls give us a baseline with the same upstream service. Cache-first reuses the closest saved answer at a similarity score of 0.70 or higher and calls that same service otherwise. That isolates the effect of reusing answers.
- **Why go beyond API calls?** Once a cache serves a hit, it skips the upstream request by design. Counting calls alone tells us how often that happened. It gives a useful cost estimate with real per-call prices, but it would reward a cache that sent a customer cancellation instructions when they asked to upgrade.
- **Why go beyond correct answers per search?** That measures answer quality. It treats a correct cached answer and a correct API answer alike, so equal accuracy could hide a large difference in paid calls.
- **Why subtract wrong answers?** Correct answers per API call can rise even while many more customers get the wrong answer. A cache with 65 right and 35 wrong on 40 calls scores 1.63 by that ratio, beating a direct route with 95 right on 100 calls. Subtract the mistakes and the cache scores 0.75 versus 0.90. Dividing accuracy by calls gives the same ranking as correct answers per call when the search counts are equal. When the groups are different sizes, use the actual counts and report calls per search for a fair comparison of call frequency.
- **Why still show accuracy and the mistakes?** The net score gives each wrong answer the same weight as a correct one. Some mistakes cost more in practice, and very low call volume can still inflate the score. A team can inspect the accuracy change and see the actual wrong answers before deciding what to do. The experiment's 20% target is evaluated on the net score.
- **Why use labelled questions?** Close matches show when reuse helps. Paraphrases test whether different wording still works. Near misses expose mistakes like returning cancellation instructions for “Do not cancel my subscription, upgrade it.” The evaluator checks the returned answer against a label after the app has answered.
- **Why choose API calls in the Flagsmith dashboard?** The setup screen asks for one primary dashboard metric. API calls captures the expected cost savings there, and CacheFit calculates the combined score from both accuracy and calls. Each simulated user makes one search, so Flagsmith's occurrence measure shows the share of searches that needed a call.

**Net correct answers per API call = (correct answers − wrong answers) ÷ API calls.** A version that makes zero calls has no score under this formula.

## First Flagsmith-connected replay

The CacheFit scoreboard for run `cachefit-aa2c32c0c3c7` reported:

| Metric | Direct API | Cache-first |
| --- | ---: | ---: |
| Searches | 81 | 119 |
| Correct answers | 81 | 111 |
| Wrong answers | 0 | 8 |
| Simulated upstream calls | 81 | 52 |
| Calls per search | 100.0% | 43.7% |
| Answer accuracy | 100.0% | 93.3% |
| Net correct per call | 1.00 | 1.98 |

Cache-first met the 20% improvement target on this replay. Its net score rose by 98.1%, while the call rate fell by 56.3 percentage points and accuracy fell by 6.7 points. The eight wrong answers came from two distinct billing questions that the cache confused with cancellation. These are app-side counts from the replay. The Flagsmith dashboard separately shows the experiment events it received.

The FAQ and queries are fictional. The cache uses cosine similarity over words with a small synonym dictionary, and the upstream simulator uses separate intent rules. The replay repeats 50 distinct questions four times. These numbers describe the simulated workload. They do not estimate real support performance or actual API costs.

## Flagsmith dashboard results

The dashboard recorded 101 control exposures and 102 cache exposures across the experiment. Control made 101 simulated API calls (100.0% of searches) and cache-first made 45 (44.1%). That is a 55.9% lower API-call rate. Flagsmith reported a greater than 99% chance of winning on its configured API-call metric. The app-side net score above comes from a single replay, with correctness measured against labelled answers.

## Run locally

Requires Python 3.10 or newer. In Windows, open the folder containing `app.py` in File Explorer, press **Ctrl+L**, type `cmd`, and press **Enter**. Run:

```cmd
py -m pip install -r requirements.txt
py -m uvicorn app:app
```

Open [127.0.0.1:8000](http://127.0.0.1:8000). Try **Do not cancel my subscription, upgrade it**, then click **Replay 200 support searches**. Local preview uses a fixed split. The manual comparison sends no experiment events. On macOS or Linux, use `python3` instead of `py`.

## Connect Flagsmith Cloud

1. In **Development**, go to **Environment Settings → Warehouse → Flagsmith → Enable**. Send a test event.
2. Create an enabled feature flag named `support_cache_policy`. Use the default text value `control`. Add a variation with key `cache` and text value `{"threshold":0.70}`. Leave its default weight at zero so the experiment controls enrollment.
3. Under **Metrics**, create **API calls** with event `api_call`, type **Occurrence**, direction **Lower is better**. Create **Correct answers** with event `correct_answer`, type **Occurrence**, direction **Higher is better**.
4. Under **Experiments**, create an experiment using the flag, with 100% enrollment, a 50/50 split and **API calls → Decrease** as the primary dashboard metric. The Python app uses the same identity for flag assignment and outcome events. Keep the threshold and split fixed while collecting results.
5. Copy the **Development Environment Key** from **SDK Keys**. Stop the preview server with **Ctrl+C**. In Windows CMD, run:

   ```cmd
   py -m pip install --upgrade -r requirements-flagsmith.txt
   set /p "FLAGSMITH_ENVIRONMENT_KEY=Paste your Flagsmith key: "
   py -m uvicorn app:app
   ```

   In macOS or Linux, use `python3` and replace the `set /p` command with `read -rs FLAGSMITH_ENVIRONMENT_KEY; export FLAGSMITH_ENVIRONMENT_KEY`. Keep your key out of GitHub and screen recordings.

6. Open the app and run one replay. In Flagsmith, click the experiment name, then click **Refresh results** on its detail page. Read the **Exposures** column for each version or scroll to the exposure chart. Leave the app running so the SDK can deliver buffered events. Each new replay creates new identities, so Flagsmith totals can include multiple replays while the app shows the current one. If dashboard exposures lag behind the app, check the dashboard timestamp and the terminal for delivery or missing-label warnings.

Gemini supported idea development. Codex implemented and checked the prototype.
