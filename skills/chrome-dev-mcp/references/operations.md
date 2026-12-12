# Page operations

Use only the section needed. Replace sample IDs and URLs with this turn's target. The global `--timeout-ms` flag goes before the operation.

## Navigation and evaluation

```bash
chrome-dev-mcp-cli navigate_page pageId=3 type=url url='https://example.com/x' timeout=30000
chrome-dev-mcp-cli evaluate_script pageId=3 waitForStableDom=false 'function=() => document.title'
```

- `navigate_page` and `new_page` have their own 10-second navigation timeout. Pass `timeout=30000` for dev servers. A slow `load` event can time out after the page has changed. Re-identify the target and take a snapshot before considering a retry. Do not repeat a possibly completed write.
- Use `waitForStableDom=false` for read-only evaluation. For element work use the current snapshot's `uid`.

## Traces, Lighthouse and heap

Check the live operation schema for the requested mode and output path. Skip global `--timeout-ms` for Performance traces and Lighthouse because they specify their own durations. A trace of a click must cover that click. Start recording before the authorized action and finish it before claiming a trace. For a full-page screenshot and trace, verify and return both paths independently. Keep heap data private and report only requested findings.

## Files

The runtime enforces the MCP child's `os.tmpdir()` on macOS for screenshots, snapshots, traces, heap snapshots and saved bodies. Inline screenshots truncate. A saved snapshot uses this form (substitute the fresh ID and a unique filename).

```bash
chrome-dev-mcp-cli take_snapshot pageId=<fresh-numeric-page-id> filePath="$(getconf DARWIN_USER_TEMP_DIR)snapshot.txt"
```

Use the same root for `filePath` and `responseFilePath` from the first attempt. If `getconf` fails or returns nothing, stop before writing. The error `is not within any of the configured workspace roots` rules out `/tmp`, `/private/tmp`, host scratchpads and repository paths. Never widen wrapper access. For `format=jpeg`, check the actual `.jpeg` file. Copy a verified artifact elsewhere afterwards only if needed.

## Network bodies

Chrome may not retain failed, redirected or streamed response bodies. An unavailable body proves neither an empty response nor request failure. Keep credentials and unrelated payloads out of the report.
