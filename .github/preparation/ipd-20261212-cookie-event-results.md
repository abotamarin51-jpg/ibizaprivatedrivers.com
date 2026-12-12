# Cookie cleanup and per-event privacy — observed QA results

Preparation only. NO MERGE / NO DEPLOY / NO GA4 CONFIGURATION CHANGE.
Date: 12 December 2026. Exclusively Ibiza Private Drivers.

## Provenance
This is a manually prepared summary of the actual job log, not a downloaded raw artifact.
Run: https://github.com/abotamarin51-jpg/ibizaprivatedrivers.com/actions/runs/48965504704
Job: 150604244216. Status: completed/success.
Tested QA commit: 9706770ee520fea4c4214a1f9f415829ccac8f49.
Published baseline: accb7ce9415d4a1c85b2f62892262bf302689cc5.
Temporary bootstrap SHA-256: 9da7c2c3a2e53253efa1f4528001175b9e19f5d251e3eac767691f925e799e46.
Public Google script retrieved at 2026-12-12T10:53:18.557329+00:00; 552160 bytes; SHA-256 7a4dd683be1fd06a9e4c18bb191e7e3a67c2d3d9c08feccdea4fc5ff72bf1563.

## Cookie results
Twelve Chromium fixture cases passed: apex/www, root/multi-day path, and unset/denied/withdrawal scenarios. These fixture cases use an inert tag, not the real Google library. The two exact observed cookies were removed, while unrelated cookies, local storage and an enquiry text fixture were retained.
Two further Chromium cases used the real Google library served locally with every browser egress request intercepted: same-tab controller withdrawal and cross-tab withdrawal. Both removed _ga and _ga_BB9SWKE384, preserved the prepared enquiry and unrelated storage, and produced no collection attempts in the observed post-withdrawal window. The explicitly attempted new synthetic event was blocked. Repeated consent grants did not add another tag or another manual page_view.
The same-tab case invokes the consent controller; it is not a new end-to-end certification of every consent-reset button, browser or device. Cookie cleanup covers the two observed cookie names and the tested host/path scopes, not arbitrary future or HttpOnly cookies.

## Per-event payload observation
A trusted synthetic WhatsApp link click on the combined temporary multi-day page produced these observations:
- page_view: 2 transport attempts, 1 observed logical sequence, no synthetic private marker.
- whatsapp_click: 2 transport attempts, 1 observed logical sequence, no synthetic private marker; exactly 1 manual dataLayer event.
- automatic click: 2 transport attempts, 1 observed logical sequence; synthetic private marker present in ep.link_url.
- scroll and user_engagement: each 2 transport attempts, 1 observed logical sequence, no synthetic private marker.
Two transport attempts are not evidence of two visits or two business leads. The observed automatic click remains a release blocker. This does not establish a historical customer-data incident.

## Other checks and isolation
All three Jekyll builds passed. Both temporary candidates retained the exact 99 sitemap URLs, 33 priority URLs, canonicals and hreflang, with parseable JSON-LD. The 75 template checks and 15 earlier withdrawal assertions passed again. This run used Chromium only; previous three-engine selector tests were not repeated here.
The browser forwarded zero external requests. The only Google download was the public JavaScript library; no collection request or real message was sent. Standard ubuntu-24.04 runner; contents:read; no deployment or artifact-upload step.
Only QA files on this branch were written. main, the protected PRs, public site files and live Analytics settings were not changed.

## Outstanding gates
releaseReady = false.
Prepare a separately authorized, stream-scoped GA4 change: disable automatic outbound click measurement while retaining verified manual contacts; consider URL-query redaction as additional protection. Never treat this plan as applied. Confirm access and that changes cannot affect Ibiza VIP Move or another stream.
Retest the effective new Google library, actual airport/selector/international contact flows, other active automatic measurements and campaign attribution. Materialize a reviewed production diff and obtain explicit publication approval before release. Commercial PR66 remains separate.
