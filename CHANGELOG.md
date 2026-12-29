# Changelog

## 0.1.2

- Requires humankeys 0.1.1, which no longer holds keys for seconds at a time.
- Results for a given seed can differ from 0.1.1.
- Updated the README, and added a link to the new website.

## 0.1.1

- `drag` works from an element to a point. The size you pass is the point's.
- `drag` scrolls until both elements are visible. It raises `ValueError` if they are too
  far apart for that, or if you drag from a point to an element that is out of sight.
- With a seeded `rng`, the pointer also starts at the same place on a Playwright page.
  Results for a given seed differ from 0.1.0.
- Cancelling just before a key or button goes down no longer releases it.

## 0.1.0

First release.
