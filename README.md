# HABIT-TOOLKIT
A program to keep track of your daily/weekly habits and improve them. It allows
you to log your daily **habits**, organized into multiple life **aspects**. After
a day's habits have been logged, the toolkit computes a daily score for each 
aspect and overall. 

To improve your score, the toolkit analyzes on which aspects you're lagging behind,
and allows you to pick a **tactic** to track over the next days, to see if your score
has improved.

## Running it
```
pip install PySide6
python main.py              # graphical interface (recommended)
python main.py --terminal   # terminal menu, no PySide6 needed
```

It starts empty: add your own areas and habits in "Settings". They are saved in
`config.json`, and your daily log in `log.db`, in `~/.local/share/habit-toolkit/`
(or `$XDG_DATA_HOME/habit-toolkit/`), away from the code, so they are never uploaded.
Versions that kept them next to the code have them moved there the first time.

To try the app, or a change to it, on made-up data instead of your own:
```
python main.py --demo        # six weeks of made-up data, kept in demo-data/
python demo/make_demo.py     # resets demo-data/ to fresh made-up data
```
To use any other folder, set `HABIT_TOOLKIT_DATA`, e.g.
`HABIT_TOOLKIT_DATA=~/test-data python main.py`.

## Aspect
An **aspect** is just a way to group habits into big areas of your life e.g.: sleep,
work, food etc. This helps you see what you're doing right and wrong currently.

## Habits
A **habit** is a specific behaviour that you want to make a part of your daily or
weekly routine, and that contributes to your well being. 

Habits can be daily or weekly (for example, twice a week, from Monday
to Sunday). A weekly habit left undone only lowers the score once there are not
enough days left to reach the goal, and it is no longer asked about that week
once you reach it.

An area can be due only on certain days: in `config.json`, `"days": "Mon-Fri"`
limits it to weekdays. So can a single habit: that way, the same area can ask
you for different things on weekdays and at the weekend. For areas limited to certain days, the "Day off" button keeps a holiday from counting.

## Notes
Notes are what makes the information in the toolkit come alive, helping you get
insights into your patterns. Each time you fail to do a habit, you have the choice
to write and store a short note, explaining what might have gone wrong. That note is
associated to that habit, and will help you to find common obstacles in your life.

## Review and tactics
The "Review" section shows how your last 7 days went: which areas are going
worse and which are going well, which habits you miss the most and the notes you
took.

From there you choose an area and write a tactic: a concrete action to improve
it (for example, leaving what you need ready the night before). You
try it out for 7 days, starting the next day, and when you fill in each day you
are asked whether you used it (it doesn't affect the score).

When the trial ends, the review compares the area's mean with that of the
previous 7 days. The tactic is considered effective if the mean rises by at
least 10 points or reaches 100% (`MIN_IMPROVEMENT` in `model.py`). If it is, you
can add it to your repertoire; if not, you can keep it in the archive. You can
try it again from either of them.
