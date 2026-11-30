# CSV cleanup CLI

A small Python command-line tool that cleans a messy contacts CSV. It trims whitespace, normalizes North American phone numbers and email addresses, title-cases names and cities, drops invalid rows, and removes duplicates (email first, then phone + name).

This is a **portfolio sample**, not a client deliverable. It ships with a messy input file, a cleaned output file, and pytest coverage for the normalizers and the CLI. All contacts in `sample_data/` are fictional.

## Tech stack

- Python 3 (standard library for the CLI itself)
- pytest for tests

The script does not call any external APIs and does not need credentials.

## Usage

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python csv_cleanup.py sample_data/messy_contacts.csv -o sample_data/cleaned_contacts.csv --report sample_data/report.txt
```

Required columns: `name`, `email`, `phone`. Optional: `city`, `notes`. The cleaned file is UTF-8 with those five columns. A short report is printed to stderr and, if you pass `--report`, written to a text file.

`--keep-invalid` writes invalid rows to the output as well, with an `issues` column, instead of dropping them.

Phone numbers are normalized to a `+1 416 555 0172` style.

## Tests

```bash
pytest -q
```

## License

MIT © 2026 Jack Heaney
