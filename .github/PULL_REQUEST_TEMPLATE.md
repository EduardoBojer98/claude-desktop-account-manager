## Summary

<!-- What this changes and why. -->

## Changes

-

## Tests

- [ ] `QT_QPA_PLATFORM=offscreen python -m unittest discover -s tests -t .` passes
- [ ] `python -m pyflakes switcher tests` is clean
- [ ] New behaviour has a test

## Documentation

- [ ] README / docs / CHANGELOG updated where behaviour changed

## Security considerations

- [ ] No real account data, UUIDs, emails, logs or session contents in code, tests or screenshots
- [ ] Nothing reads or writes Claude sign-in data or `~/.claude`
- [ ] Changes to Claude Desktop's files keep "backup first, never overwrite"
