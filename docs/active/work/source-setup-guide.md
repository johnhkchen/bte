# BTE Source Setup Guide

BTE uses five data sources for workflow discovery and customer research.
Two require API keys; the rest work out of the box.

## Sources

### Hacker News (Algolia API)
- **Auth**: None required
- **Rate limit**: ~0.5 req/s (polite use)
- **Use**: "Ask HN" posts, workflow discussions, developer pain points
- **Docs**: https://hn.algolia.com/api

### StackExchange API
- **Auth**: Optional free key (raises daily quota from 300 to 10,000 requests)
- **Rate limit**: 30 req/s with key, ~5 req/s polite without
- **Use**: Q&A about manual work, workflow automation questions
- **Setup**:
  1. Register at https://stackapps.com/apps/oauth/register
  2. Set `STACKEXCHANGE_API_KEY` environment variable
- **Docs**: https://api.stackexchange.com/docs

### O\*NET Web Services
- **Auth**: Free API key required
- **Rate limit**: Best-effort, back off on 429
- **Use**: Structured occupation task data, job role analysis
- **Setup**:
  1. Register at https://services.onetcenter.org/developer
  2. Set `ONET_API_KEY` environment variable
- **Docs**: https://services.onetcenter.org/reference/

### DEV.to (Forem API)
- **Auth**: None required
- **Rate limit**: 3 req/s
- **Use**: Developer articles about automation, workflow pain points
- **Docs**: https://developers.forem.com/api/v1

### Discourse (Public Forums)
- **Auth**: None (public forums only)
- **Rate limit**: ~200 req/min per instance
- **Use**: Make.com and n8n community discussions about automation workflows
- **Default instances**: Make Community, n8n Community

## Configuration

Create `~/.bte/sources.yaml` to override default rate limits and add
custom Discourse instances. All fields are optional; missing fields use
the defaults shown.

```yaml
# Rate policies per source
hackernews:
  requests_per_second: 0.5
  daily_budget: 0  # 0 = unlimited

stackexchange:
  requests_per_second: 5.0
  daily_budget: 300  # 10000 with API key
  api_key_env: STACKEXCHANGE_API_KEY

onet:
  requests_per_second: 1.0
  daily_budget: 0
  api_key_env: ONET_API_KEY

devto:
  requests_per_second: 3.0
  daily_budget: 0

discourse:
  requests_per_second: 3.0
  daily_budget: 0

# Custom Discourse instances
discourse_instances:
  - name: make
    base_url: https://community.make.com
  - name: n8n
    base_url: https://community.n8n.io
  # Add more:
  # - name: zapier
  #   base_url: https://community.zapier.com
```

## Quick Start

```bash
# Works immediately — no API keys needed
uv run bte mine --sources hackernews

# With StackExchange (optional key for higher quota)
export STACKEXCHANGE_API_KEY=your_key_here
uv run bte mine --sources hackernews,stackexchange

# Full pipeline with O*NET (requires key)
export ONET_API_KEY=your_key_here
uv run bte mine
```
