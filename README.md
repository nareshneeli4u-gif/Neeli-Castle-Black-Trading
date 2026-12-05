# My Sector Desk · India

Your own stock dashboard. Every trading evening it downloads NSE's closing data, works out the strongest sectors and the best swing setups for the next day, and updates three web pages:

- **A+ Today** (index.html, the main page): market cycle → sector rotation → Stage 2 leaders in focus sectors → reasons not to trade → the A+ list with position sizes (0.5–1% risk, 10–40% position)
- **Journal** (journal.html): log trades, weekend review of losses, your numbers in R (saved in your browser; download a backup weekly)
- **Market** (market.html): market mood, leading sectors, highs vs lows, all sectors ranked
- **Swing setups** (swing.html): Breakouts, Near-pivot setups and Pullbacks, each with entry, stop, quantity and targets, plus the full Stage 2 list
- **Cooking** (cooking.html): early signs (base tightening, change of character, RS line leading, pocket pivots, volume dry-up, coiling) to put on a watchlist

## Setting it up (one time, about 15 minutes)

1. **Make a free GitHub account** at github.com (Sign up). Confirm your email.
2. **Make a new repository** (a project folder): click **+** at the top right → **New repository**.
   Name it `my-sector-desk`, choose **Public**, then click **Create repository**.
3. **Upload the files**: on the new page click **uploading an existing file**.
   Unzip `my-sector-desk.zip` on your computer, open the folder, select everything inside it
   (including the `.github` folder) and drag it into the browser. Click **Commit changes**.
   *Tip:* the `.github` folder may be hidden on your computer. On Windows: View → Show → Hidden items. On Mac: press Cmd + Shift + . (dot).
4. **Let the program save its work**: **Settings** → **Actions** → **General** → under *Workflow permissions* pick
   **Read and write permissions** → **Save**.
5. **Turn on the website**: **Settings** → **Pages** → *Source*: **Deploy from a branch** → Branch **main**, folder **/docs** → **Save**.
   After a minute the page shows your link, like `https://yourname.github.io/my-sector-desk/`.
6. **Run it the first time**: **Actions** tab → click **Daily update** → **Run workflow** → **Run workflow**.
   The first run downloads about 15 months of history and takes about 10 minutes. After that it runs by itself every weekday evening.

Until the first run finishes, the pages show sample data with a red "SAMPLE DATA" note.

## Daily email (optional)

Every trading evening between about 7:30 and 8 PM you get one email with everything: the verdict, market mood, all swing setups with entry and stop, leading and all sectors, early setups, new IPOs and the Stage 2 leaders, with the full lists attached as CSV files.
To switch it on, add three secrets under **Settings → Secrets and variables → Actions**: `MAIL_USER` (your Gmail), `MAIL_PASS` (a Gmail App Password from myaccount.google.com/apppasswords) and `MAIL_TO` (where to send it).

## Changing the filters

Open `scanner/settings.py` on GitHub, click the pencil icon, change a number, and click **Commit changes**. Each setting has a note saying what it does (minimum turnover, RS cut-off, how close to the pivot counts as "near", and so on).

## If something goes wrong

Open the **Actions** tab. A red cross means a run failed; click it to see the message. NSE sometimes publishes late or blocks a download for a while, and the 10 PM run tries again. You can also press **Run workflow** any time.

For study only. Not buy or sell advice.
