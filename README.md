# DREADMAIL

```
     _.-~~~~~-._
   .'           '.
  /               \
 | .---.     .---. |
 | |▓▓▓|     |▓▓▓| |
 | '---'     '---' |
  |      /_\      |
   \             /
    '.         .'
    |_|_|_|_|_|_|
    '-._______.-'

 ____   ____   _____     _     ____   __  __     _     ___  _
|  _ \ |  _ \ | ____|   / \   |  _ \ |  \/  |   / \   |_ _|| |
| | | || |_) ||  _|    / _ \  | | | || |\/| |  / _ \   | | | |
| |_| ||  _ < | |___  / ___ \ | |_| || |  | | / ___ \  | | | |___
|____/ |_| \_\|_____|/_/   \_\|____/ |_|  |_|/_/   \_\|___||_____|

   ☠ T H E   D A R K   P O S T   O F   T H E   V O I D ☠
```

> **For educational purposes only.** Use it responsibly and legally. See [DISCLAIMER.md](DISCLAIMER.md).

A dark-fantasy terminal client for free disposable email. Pick a mail service, create a throwaway address, read the messages (activation codes and links included), then delete it when you're done. 

**Zero dependencies.** Python standard library only.

## Features

- **4 free mail services** to choose from, all tested against their live APIs:

  | Service | Notes |
  |---|---|
  | **Guerrilla Mail** | Pick from 10 domains: `sharklasers.com`, `guerrillamail.com/.net/.org/.biz/.de`, `guerrillamailblock.com`, `grr.la`, `pokemail.net`, `spam4.me`. Messages live about 1 hour. |
  | **Mail.tm** | Open API with a real account. Banishing deletes the account on the server. |
  | **Temp-Mail.io** | Random address. Unofficial public API. Banishing deletes the address. |
  | **Maildrop.cc** | Choose any name. **Inboxes are public**, so anyone can read them. |

- **Interactive mailbox:** a full-screen inbox that always shows your current address and mail service. Move with the arrow keys, open a message with ENTER, and it refreshes itself every 10 seconds. New mail is flagged.
- **Copy to clipboard:** one key copies your address, the activation code, or the first link
- Plain-list inbox, full-message reader, raw source view, and a live new-mail watcher for terminals that can't run the full-screen view
- Message reader shows the **full text**, and pulls out **possible activation codes** and **every link**
- Dark-fantasy interface: rune rain intro, skull and title art, boxed menus
- Your current temp email is saved between runs in `~/.dreadmail_session.json`

## Prerequisites

- **Python 3.8 or newer**
- An internet connection
- A UTF-8 terminal (Windows Terminal, iTerm, GNOME Terminal, Kitty, etc.)

There are no third-party Python packages. `requirements.txt` exists only for tools that expect one.

### Installing Python

**Debian / Ubuntu / Kali**
```bash
sudo apt update && sudo apt install python3
```
**Fedora** `sudo dnf install python3`  
**Arch** `sudo pacman -S python`  
**macOS** `brew install python`  
**Windows** install from [python.org](https://www.python.org/downloads/) (tick "Add python.exe to PATH") or the Microsoft Store, then use `python` or `py -3` instead of `python3`.

## Install and run

**Do I have to install any Python packages?** No. DREADMAIL uses only the Python standard library, so there is nothing to `pip install`. The only thing you need is Python 3.8+ itself.

Pick whichever is easiest:

```bash
# A) Run it straight from the folder (Linux/macOS)
git clone https://github.com/SoftwareSinner/DreadMail.git
cd DreadMail
./run.sh --quick          # Windows: run.bat --quick

# B) Install a `dreadmail` command with pipx
pipx install git+https://github.com/SoftwareSinner/DreadMail.git
dreadmail --quick

# C) Plain Python
python3 dreadmail.py
```

`--quick` summons a throwaway mailbox on the first working mail service and drops you straight into the interactive inbox. Run `dreadmail --doctor` any time to check your setup.

DREADMAIL never installs software on your machine. It needs nothing beyond Python.

Flags:

| Flag | Effect |
|---|---|
| `--quick` | Summon a mailbox (or reuse your current one) and open the interactive inbox immediately. |
| `--doctor` | Check Python, test every mail service, check the clipboard tool. |
| `--safe` | Plain ASCII glyphs. Use it if the skulls or boxes look crooked in your terminal or font. |
| `--no-intro` | Skip the opening animation. |

On first launch with no mailbox, it offers to summon one for you.

## The interactive mailbox

Menu option `2` (or `--quick`) opens a full-screen inbox. The top panel always shows your mail service and current temp email address.

| Key | Action |
|---|---|
| Up / Down (or `k` / `j`) | Select a message |
| ENTER | Open the selected message |
| `r` | Refresh now (it also refreshes every 10 seconds) |
| `a` | Copy your temp address to the clipboard |
| `b` | Delete the temp email (asks you to confirm with `y`) |
| `q` / ESC | Back to the menu |

Inside a message:

| Key | Action |
|---|---|
| Up / Down, PgUp / PgDn | Scroll |
| `y` | Copy the first detected activation code |
| `l` | Copy the first link |
| `q` / ESC | Back to the inbox |

Clipboard copy uses `clip` (Windows), `pbcopy` (macOS), or `wl-copy` / `xclip` / `xsel` (Linux). If none is installed the tool says so and everything else still works.
## The main menu

Each option has a dark name and a plain description, shown right in the menu.

| Key | Name | What it does |
|---|---|---|
| `1` | **Summon** | Create a new temp email: pick a mail service, a domain (where offered), and a name |
| `2` | **Mailbox** | Open your inbox full-screen, live and interactive (the main one to use) |
| `3` | **Identity** | Show the temp email address you are currently using |
| `4` | **Scry** | Quick inbox list that prints and returns (not interactive) |
| `5` | **Unseal** | Read one message in full and pull out codes and links |
| `6` | **Raw Runes** | Show a message's raw source / HTML |
| `7` | **Watch** | Print an alert whenever new mail arrives (Ctrl+C to stop) |
| `8` | **Banish** | Delete your temp email and clear the saved session |
| `0` | **Depart** | Exit |

Typical use: `1` to create an address, use it to sign up somewhere, `2` to watch the inbox and read the email, `y` to copy the code, then `b` (or `8`) to delete it.

The screen adapts to your terminal size, so the menu never overflows a small window. Terminals of 60x24 or larger are comfortable.
## Limitations

- Disposable inboxes are **not private** and are deleted after a short time. Never use them for anything sensitive.
- Many sites block known disposable domains, so some signups will be rejected. Try another mail service or domain.
- Free services change without warning. During testing, 1secmail (broken TLS certificate), Mail.gw (connection refused), and TempMail.lol (now requires a key) failed, so they are not included. If a mail service stops working, open an issue.
- Temp-Mail.io uses an unofficial endpoint that could change at any time.
- This is an unofficial client, not affiliated with any of these services.

## Disclaimer

**This project is for educational purposes only.** You are responsible for how you use it, and you must follow the law and the terms of every service you touch. Do not use it for fraud, spam, harassment, abusing promotions, or evading bans and verification you are not allowed to bypass. Read the full [DISCLAIMER.md](DISCLAIMER.md).

## Troubleshooting

| Problem | Fix |
|---|---|
| `python3: command not found` | Install Python (see above). On Windows use `run.bat` or `py -3`. |
| Mailbox says it needs a terminal | Run it in a real terminal, not a piped or embedded console. |
| Skulls or box edges look crooked | Run with `--safe`, or use a terminal font with good Unicode support. |
| Garbled `[38;5;...m` text | Your terminal doesn't support ANSI colors. Use Windows Terminal or a modern terminal. |
| "Could not create the temp email" | The service may be down, rate-limiting, or the name is taken. Try another service or name. |
| No code detected | Read the full text in the mailbox, or use option `6` for the raw body. |

## Contributing

Issues and pull requests are welcome. Adding a mail service means writing one small class in `dreadmail.py` with `create`, `list_messages`, `get_message`, and `burn`.

## License

None. Do whatever you want with it.
