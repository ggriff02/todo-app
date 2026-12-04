# Daily To-Do (Shiny for Python)

A to-do list with a tab for each color-coded category, deadlines, a month calendar, weekly
goals (Monday to Sunday), and a daily Top 3 that resets at midnight. Job tasks can carry a
company.

## Run it on your laptop (VS Code)

1. Open the `todo-app` folder in VS Code.
2. Open a terminal (Terminal > New Terminal) and create a virtual environment:
   ```
   python -m venv .venv
   .venv\Scripts\activate          # Windows / Surface
   pip install -r requirements.txt
   ```
3. Start the app:
   ```
   shiny run --reload app.py
   ```
4. Open http://127.0.0.1:8000. `--reload` refreshes the app whenever you save a file.

With no settings, tasks are saved in `data/todo.db` on your laptop.

## Files

| File | What it does |
|---|---|
| `app.py` | Page layout and what happens when you click things |
| `ui_tasks.py` | How tasks, Top 3, goals and the calendar are drawn |
| `logic.py` | Small helpers: dates, colors, progress rings |
| `todo_db.py` | Saving and loading (SQLite on your laptop, Postgres online) |
| `www/styles.css` | Colors, fonts, spacing. Edit this to change the look. |
| `www/app.js` | Small browser helpers (Enter to add, your local date) |

## Using your Neon database on your laptop

Your Neon project is **todo-app** in the Neon Console. To make the laptop copy use it
(so it shows the same tasks as your phone), create a file named `.env.local` in this
folder with one line:

    DATABASE_URL=<your connection string from Neon's Connect button>

`.env.local` is in `.gitignore`, so the password never goes to GitHub. Without the
file, the app uses a local test database in `data/` instead.

## Categories and projects

Open **Categories & projects** at the bottom of the Today page to rename or recolor a
category (pick a palette color or any color with the rainbow dot), and to add projects
inside it, such as one per MBA class. Each project uses a shade of its category's color;
click the little squares next to a project to choose its shade. Recoloring a category
recolors all its projects.

## Changing the handwriting font

The date uses the brush-pen Google font **Kaushan Script**. To try another one (for example `Damion`):
1. In `www/styles.css`, change `--script-font: 'Ms Madi';`
2. In `app.py`, change `family=Kaushan+Script` in the Google Fonts link (spaces become `+`).

## Settings (environment variables)

| Name | Purpose |
|---|---|
| `DATABASE_URL` | A Postgres connection string. Without it, the app uses the local SQLite file. |
| `APP_PASSWORD` | If set, the app asks for this passcode. Each device remembers it after the first time. |

## Putting it online (phone + laptop)

1. Make a free Postgres database (for example, Neon or Supabase) and copy its connection string.
2. Push this folder to a GitHub repository.
3. Deploy with Posit Connect Cloud (connect.posit.cloud), picking `app.py` as the main file.
   Add `DATABASE_URL` and `APP_PASSWORD` as secrets/environment variables.
4. On your phone, open the link and choose "Add to Home Screen" so it opens like an app.

Don't rely on the SQLite file once the app is hosted. Hosting services can wipe local
files when the app restarts or you redeploy.
