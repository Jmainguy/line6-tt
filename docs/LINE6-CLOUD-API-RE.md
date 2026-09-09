# Line 6 legacy Cloud API — independent reverse engineering

Observed against `https://line6.com/api/rest/v1` on 2026-09-08 using AMPLIFi
Remote 2.61.0 semantics. Credentials and tokens are intentionally not recorded.

## Client-derived contract

The official Android APK contains a Retrofit interface in
`com.line6.amplifi.cloud.network.Line6API`. It is the closest thing to a service
specification; the server has no OpenAPI or Swagger document.

All requests add `appname=AMPLIFi Remote` and `appver=2.61.0`. Login is
form-encoded `POST /login` with `apikey`, `user`, and `pass`. Other reads are GETs.

| Operation | Method and path | Parameters |
|---|---|---|
| Search | `GET /customtone/tones?format=json&records=30` | `token`, `search`, `midi_id`, `compatible` |
| Song matching | same | `token`, `artist`, `song`, `genre`, `midi_id`, `compatible` |
| My tones | `GET /customtone/tones?format=json&mytones=1` | `token`, `favorites`, `records`, `midi_id`, `compatible` |
| Download | `GET /customtone/tone?format=json` | `token`, `id` |
| Favorite | `GET /customtone/favorite?format=json` | `token`, `id`, `songs_id` |
| Unfavorite | same plus `remove=1` | `token`, `id`, `songs_id` |
| Rate/unrate | `GET /customtone/rate` or `/customtone/unrate` | `token`, `id`, and rating for rate |
| Share/unshare/delete | corresponding `/customtone/*` route | `token`, `id` |
| Upload/update/publish | multipart `POST /customtone/tone` | `token`, optional `id`/`public`, `upload` preset body |

Mutating operations were identified but not invoked during discovery.

## Live black-box findings

- AMPLIFi TT's native MIDI/product ID is `2097157`.
- An empty manual `search` returns zero tones. `search=*` is an undocumented
  working wildcard and is suitable for discovery.
- `records=N` returns the first N records. Values through 2,000 were accepted.
  The official app simulates pagination by requesting increasingly large prefixes;
  the `page` parameter does not advance TT results.
- A 2,000-record wildcard request took about 22 seconds. Five hundred is a more
  practical interactive discovery window.
- Manual search compatibility filtering is inconsistent: responses can include
  AMPLIFi 30, 75, 150, FX100, and TT records regardless of requested TT ID. This
  appears intentional family compatibility, but clients must inspect returned
  `midi_id`/`hardware` rather than trusting the query filter.
- Search response data is `{ "tones": [...] }`. An account with no favorites can
  instead return `data: []`, so clients must accept both shapes.
- My Tones uses cumulative `records` sizing. The tested account returned 50 tones.
- Tone download returns the `L6Preset` document directly, not a normal API result
  envelope.
- Current TT-compatible search results often have an empty `amp` field even though
  older server examples populated it. This is server data, not a parser failure.
- Useful list metadata includes `rating`, `downloads`, `recommended`, `favorite`,
  `users_rating`, `style`, `sub_style`, `band`, `guitarist`, `hardware`, `midi_id`,
  `song`, `comments`, `posted`, and `tone_url`.

## Discovery strategy

Use `search=*` with `records=1000`, then rank locally. “Highest rated” sorts numeric
`rating` descending and uses downloads as a tie-breaker. “Most popular” sorts
numeric downloads descending and is the default. Dedicated artist/song/genre searches should use
their real fields, not overload the manual `search` field.
