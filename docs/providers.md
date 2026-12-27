# Adding a provider

Implement `ProviderAdapter` from `lumenos.providers.base` in your own package and register it:

```toml
[project.entry-points."lumenos.providers"]
myprovider = "my_package:MyAdapter"
```

Installing the package is the permission step. LUMENOS never downloads or loads code from the web app, and a plugin runs with full rights, so install only what you trust. `lumenos/providers/fixture.py` is the smallest complete example.

Rules for adapters:

- Declare only settings the model has. Anything undeclared is refused before a request is made.
- Set `prices` to `None` when you cannot confirm a price. Give the source and the date when you can.
- Raise `ProviderError(retryable=True)` only when the request certainly did no billable work.
- For asynchronous APIs return `Result(task=...)`, set `resumable = True` and check the host of every URL you follow.
- Do not log keys, prompts or image data.
