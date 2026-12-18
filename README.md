# The Brief: a daily paper for e-readers

Every morning GitHub makes a short newspaper PDF (news from RSS feeds, written up by Claude)
and publishes it on a free GitHub Pages site. A small KOReader plugin on the e-reader
downloads it when the device wakes after 8:00. It's set up for a 6.8" Kindle Paperwhite.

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

## Kindle setup (jailbroken, with KOReader)

The plugin already points at `https://kgainey89-hub.github.io/daily-paper/`.

1. Plug the Kindle into a computer and copy the `kindle/dailypaper.koplugin` folder into `koreader/plugins/`.
2. Restart KOReader. In **Settings (gear) > Network > Action when Wi-Fi is off**, choose "turn on"
   so it can fetch the paper without asking.
3. After 8:00, wake the Kindle and the paper downloads to the `Daily Paper` folder.
   You can also use **Tools > Daily paper > Open today's paper**. The last 7 issues are kept.

The same plugin works in KOReader on Android devices such as a Boox (set `color: true` and the
page size in `config.yaml`).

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
