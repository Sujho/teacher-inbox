# Make Sujho better

Sujho is a WhatsApp assistant for teachers. It helps them prepare for class, create teaching materials, assess work and think through problems.

You're joining us at an early stage. We've included a working version of the product and a sample of conversations from this period.

**What would you change?**

Use the product, read the conversations and explore the code. Pick one improvement you think matters and implement it. Show us what led you to it and how you know it's better.

One improvement is enough. You can change any part of the supplied app. The browser stands in for the teacher's phone, and you don't need to connect to WhatsApp or any Sujho service.

AI tools are welcome. Keep your solution private.

## Start here

1. [Use this template](https://github.com/Sujho/teacher-inbox/generate) to create a **private** repository under your own GitHub account. Name it `sujho-take-home`. Please don’t fork the public repo.
2. In your private repo, go to **Settings → Collaborators → Add people** and invite [@abhishektayal2802](https://github.com/abhishektayal2802) before you start. You can begin while the invitation is pending.
3. Clone your private copy. Commit and push to its default branch as you work. We’ll follow your progress through the commits you push.

Keep credentials, personal data and local runs out of Git.

## Run the inbox

You'll need [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.11–3.14. For live chat, you'll need your own OpenAI API key with GPT-5.5 access. Live calls, web searches and image generation can incur charges on your account. The archive and tests work offline after setup.

From the root of your private copy, run

```sh
uv run python run.py
```

The first run installs dependencies. If `OPENAI_API_KEY` is unset, the terminal asks for your key. Input is hidden and the app keeps the key in memory for this run. Press Enter to browse offline. To ignore a saved key, add `--offline`. Restart to switch modes.

Open [the inbox](http://127.0.0.1:8787) on the same computer. If the port is busy, add `--port 8788` to the command and use the address it prints. Stop the server with Ctrl+C.

## Using the app

- **Archive** — Browse the sidebar or choose **Open all conversations as text**. The same conversation IDs appear in both views and in `web/examples.json`.
- **New chat** — Use a fictional teacher profile and fictional classroom materials. Each chat is independent. You can attach JPEGs, PNGs and PDFs. Open **Inspect turn** under a reply to see the model's input instructions, output, tool activity and usage.
- **Privacy** — Live messages and files go to OpenAI. The app requests stored responses for conversational context and saves a local copy of chats and files in `runs/inbox/`. Older remote responses may expire. The app never sends the archive automatically.

The archive contains one randomly selected session per active teacher account from 27 May to 9 June. We removed identifying details and original files, paraphrased and shortened messages, and grouped consecutive replies. Brackets mark omissions or context. File cards describe attachments. Some conversations start midstream.

This local adaptation includes a small classroom library and a basic Markdown PDF renderer. Live chat uses the OpenAI Responses API. Image generation and editing require GPT Image 2 access.

## Checks

Run the offline tests and linter with

```sh
uv run python -m unittest
uv run ruff check .
```

## When you’re done

Fill in [NOTES.md](NOTES.md), including any setup changes we need to try your work. Push your final commit and reply to your invitation email with the link to your private repository.
