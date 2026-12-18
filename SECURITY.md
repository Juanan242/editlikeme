# Security policy

## Supported versions

EditLikeMe has no stable release yet. Security fixes go into the latest version on `main`.

## Reporting a vulnerability

Please do not report security problems in public issues.

Use GitHub's private reporting instead: go to the **Security** tab of this repository and click **Report a vulnerability**. Include what you found, how to reproduce it and what could happen if someone used it.

You should get a first answer within 7 days. Once the problem is confirmed, it will be fixed and you will be credited in the release notes, unless you prefer not to be.

## Scope

EditLikeMe reads and writes DaVinci Resolve timeline files (`.drt`) and runs ffmpeg on local media. Reports that are especially useful:

- A crafted `.drt` or media file that makes EditLikeMe write outside the output folder or run commands.
- Leaks of local paths or personal data into generated files.
- Instructions in the agent skill that could make an AI agent run unsafe commands.

## What is not a vulnerability

EditLikeMe runs ffmpeg and a local transcription model on the media you give it, and reads the timeline files you give it. Running it on a file you do not trust is therefore like opening that file in other video tools, and that alone is not a vulnerability. The cases above, where a crafted file makes EditLikeMe do more than it was asked to, are in scope.
