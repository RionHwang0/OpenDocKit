<a id="epub-2d4160238eb1908a532c"></a>
# Release notes 2.4

<a id="epub-0a1f8c8cb9a8a73383ac"></a>
# Release notes 2.4

<a id="epub-34fe8f3a55947d4c320b"></a>
## Added

- `--json` output for the command line tool
- Retry with backoff for uploads

<a id="epub-e4ffa9587388f44cbaf1"></a>
## Fixed

| Issue | Area | Fix |
| --- | --- | --- |
| #812 | Export | Dates lost their time zone |
| #840 | Login | Session expired during upload |

```txt
client.upload(path, retries=3)
```