# examples/

Everything here is **SYNTHETIC**: invented to show file formats. None of it is real account data,
real fills, or real equity.

| file | what it shows |
|---|---|
| `account.example.json` | shape of an account snapshot (`signals.py --account`) |
| `journal.header.csv` | header of `journal.csv` (used by the tests) |
| `sample_journal.csv` | what `journal.csv` rows look like (synthetic numbers) |
| `sample_trades.csv` | what `trades.csv` rows look like (synthetic) |
| `sample_catalyst_candidates.json` | the file the catalyst scan writes and `run_daily.py --catalysts` reads |
