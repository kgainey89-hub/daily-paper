# Daily paper for e-readers

Every morning GitHub makes a short newspaper PDF (news from RSS feeds, written up by Claude)
and publishes it on a free GitHub Pages site. A small KOReader plugin on the e-reader
downloads it when the device wakes after 8:00. It's set up for a Boox Go Color 7 Gen 2
(colour, 4.2 x 5.6 in pages) and works on a jailbroken Kindle too.

## What's here

| File | What it does |
|---|---|
| `config.yaml` | Name, language (Chinese with pinyin, or English), page size, colour, news sections and feeds, back-page extras. Edit this to change the paper. |
| `generate.py` | Reads the feeds, asks Claude to write the issue, makes `public/paper.pdf`. |
| `paper/template.html` | The newspaper layout. |
| `.github/workflows/daily.yml` | Runs every day at 7:10 AM Singapore time and publishes the PDF. |
| `kindle/dailypaper.koplugin` | KOReader plugin that downloads the paper. |

## One-time setup

1. **GitHub:** make a free account, then create a public repository named `daily-paper` with these files.
2. **Claude API key:** at platform.claude.com, create an API key and add a little credit
   (set a monthly spend limit while you're there).
3. In the repository, go to **Settings > Secrets and variables > Actions > New repository secret**.
   Name it `ANTHROPIC_API_KEY` and paste the key.
4. **Settings > Pages > Build and deployment > Source: GitHub Actions.**
5. **Actions > Daily paper > Run workflow** to make the first issue. It appears at
   `https://kgainey89-hub.github.io/daily-paper/paper.pdf`.

## Boox Go Color 7 setup

1. Install KOReader for Android: download the latest `koreader-android-arm64-*.apk` from
   github.com/koreader/koreader/releases on the Boox and open it.
2. In `kindle/dailypaper.koplugin/main.lua`, set `PAPER_URL` (see below).
3. Copy the `dailypaper.koplugin` folder into `koreader/plugins/` on the Boox's storage
   (USB cable, or via the Boox's file transfer).
4. In the Boox app settings for KOReader, turn off battery optimisation / freezing so it can fetch in the background.
5. Open KOReader; after 8:00 the paper downloads to the `Daily Paper` folder,
   or use **Tools > Daily paper > Open today's paper**.

## Kindle setup (jailbroken)

1. In `kindle/dailypaper.koplugin/main.lua`, set `PAPER_URL` to
   `https://kgainey89-hub.github.io/daily-paper/`.
2. Plug the Kindle into a computer and copy the `dailypaper.koplugin` folder into `koreader/plugins/`.
3. Restart KOReader. In **Settings (gear) > Network > Action when Wi-Fi is off**, choose "turn on"
   so it can fetch the paper without asking.
4. After 8:00, wake the Kindle and the paper downloads to the `Daily Paper` folder.
   You can also use **Tools > Daily paper > Open today's paper**.

Without the plugin, you can add `https://kgainey89-hub.github.io/daily-paper/opds.xml` as an
OPDS catalogue in KOReader and download the paper from there by hand.

## Cost

GitHub Actions and Pages are free for a public repository. With `claude-opus-5-5` the Claude API
costs roughly US$0.10-0.20 a day. Switching `model` in `config.yaml` to `claude-haiku-5-5` brings it
under a cent a day.

## Notes

- The repository and the PDF are public (anyone with the address can read it). The paper only holds
  news and general content, nothing personal, unless you add personal sections.
- Test the layout without Claude: `python generate.py --sample some-content.json`.
