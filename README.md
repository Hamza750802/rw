# RedditWatcher

Monitor Reddit for marketing opportunities with AI-powered reply suggestions.

## Setup

```bash
pip install -r requirements.txt
```

Set your OpenAI API key:
```bash
export REDDITWATCHER_AI_KEY=sk-your-key
```

## Usage

```bash
python -m redditwatcher scan --no-ai          # scan all products, no AI
python -m redditwatcher scan --time day        # today's posts only
python -m redditwatcher scan -p cheaptts       # scan one product
python -m redditwatcher monitor                # continuous monitoring
python -m redditwatcher history                # view past results
```

## Config

Edit `config.yaml` to add products and keywords.
