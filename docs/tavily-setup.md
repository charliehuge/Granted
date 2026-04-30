# What is Tavily, and why does Granted use it?

## The short version

Tavily is a web search service built specifically for AI tools. When Granted's agent runs a discovery sweep, it uses Tavily to search the web for grants — the same way you'd Google something, but with results formatted so the AI can read and reason about them. You need a Tavily account and API key to use Granted.

**The good news:** Tavily has a free tier that includes 1,000 searches per month, which is more than enough for most nonprofit grant discovery runs.

---

## Step-by-step setup

### 1. Create a Tavily account

Go to [app.tavily.com](https://app.tavily.com) and sign up. You can use your Google account or email. No credit card is required for the free tier.

### 2. Get your API key

Once you're logged in:
- Click your account name in the top-right corner
- Select **API Keys**
- Copy the key that starts with `tvly-`

Your key will look something like: `tvly-AbCdEfGhIjKlMnOpQrStUvWxYz`

### 3. Add the key to your `.env` file

Open the `.env` file in the Granted folder (create it from `.env.example` if you haven't already):

```bash
cp .env.example .env
```

Then edit `.env` and paste your key:

```
TAVILY_API_KEY=tvly-your-key-here
```

That's it. Granted will pick it up automatically when you run a command.

---

## How Tavily is used in Granted

When you run `python main.py discover profiles/my_org.yaml`, the agent:

1. **Generates search queries** based on your org's mission, programs, geography, and populations served — things like "arts culture grants Asheville NC 2026" or "BIPOC youth workforce development grants North Carolina."

2. **Searches the web** using Tavily, which returns titles, URLs, and summaries of relevant pages.

3. **Fetches the full text** of promising grant pages using Tavily's extract feature — so the agent can read the actual eligibility requirements, deadlines, and application questions.

4. **Evaluates fit** and adds qualifying grants to your ledger.

All of this happens automatically. You just review the ledger afterward.

---

## Cost

Tavily's free tier includes **1,000 searches per month**. A single `discover` run uses roughly 20–40 searches (12–15 web searches + page fetches). That means you can run the discovery sweep **25–50 times per month** on the free tier before hitting the limit.

If you're running Granted for multiple organizations, or running it very frequently, you may need the paid tier ($20–50/month depending on volume). Check [tavily.com/pricing](https://tavily.com/pricing) for current rates.

---

## Privacy note

Your search queries are sent to Tavily's servers. They do not contain your nonprofit's private data — only the search terms the agent generates (e.g., "arts grants Western North Carolina"). Your nonprofit profile YAML stays on your machine.

---

## Troubleshooting

**"Missing required environment variable: TAVILY_API_KEY"**
Your `.env` file is missing the key or is in the wrong directory. Make sure `.env` is in the root `Granted/` folder (same level as `main.py`), and that it contains `TAVILY_API_KEY=tvly-...`.

**"No results found" for all searches**
Check that your API key is valid by logging into app.tavily.com and verifying it under API Keys. If the key looks right, you may have hit your monthly limit.

**Rate limit errors**
You've used all your free searches for the month. Either wait until the next billing cycle or upgrade to a paid Tavily plan.
