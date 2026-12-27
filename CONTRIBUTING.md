# Contributing

`make setup`, then `make lint test e2e` before a pull request.

- Never present simulated output as real. Test images carry the `fixture` origin.
- Do not add a price, a benchmark number or a model without a source or a way to rerun it.
- Changes to ranking need a benchmark run in the pull request. Tune on the tuning split only.
- Put rules in services, not in routes, so that the web app, agents and CLI stay consistent.
